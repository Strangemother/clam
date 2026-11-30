const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

function createConsole(
  webSocketClass, location = { protocol: "http:", hostname: "localhost" }
) {
  let app;
  const sockets = [];
  class FakeWebSocket {
    static OPEN = 1;
    constructor(url) {
      if (url === "invalid") throw new Error("invalid URL");
      this.url = url;
      this.readyState = 0;
      sockets.push(this);
    }
    send(message) {
      this.sent = message;
    }
    close() {
      this.closed = true;
    }
  }
  const context = {
    Vue: {
      createApp(options) {
        app = options.data();
        for (const [name, method] of Object.entries(options.methods)) {
          app[name] = method.bind(app);
        }
        for (const [name, getter] of Object.entries(options.computed)) {
          Object.defineProperty(app, name, { get: getter.bind(app) });
        }
        return { mount() {} };
      },
    },
    WebSocket: webSocketClass || FakeWebSocket,
    location,
  };
  const source = fs.readFileSync(
    path.join(__dirname, "../ui/static/ui.js"), "utf8"
  );
  vm.runInNewContext(source, context);
  return { app, sockets, FakeWebSocket };
}

test("derives the WebSocket address from a forwarded Codespaces URL", () => {
  const { app } = createConsole(undefined, {
    protocol: "https:",
    hostname: "possessed-sorcery-9wgj4ww9x36vv-9090.app.github.dev",
  });
  assert.equal(
    app.url,
    "wss://possessed-sorcery-9wgj4ww9x36vv-9091.app.github.dev/socket"
  );
});

test("keeps the existing default for other HTTPS hosts", () => {
  const { app } = createConsole(undefined, {
    protocol: "https:", hostname: "example.com",
  });
  assert.equal(app.url, "wss://example.com:9091/socket");
});

async function waitFor(condition) {
  const deadline = Date.now() + 3000;
  while (!condition()) {
    if (Date.now() > deadline) throw new Error("Timed out waiting for event");
    await new Promise((resolve) => setTimeout(resolve, 10));
  }
}

test("connects, sends, receives and disconnects", () => {
  const { app, sockets, FakeWebSocket } = createConsole();
  assert.equal(app.connectionLabel, "Connect");
  app.toggleConnection();
  assert.equal(sockets[0].url, "ws://localhost:9091/socket");
  assert.equal(app.status, "connecting");
  app.connect();
  assert.equal(sockets.length, 1);
  sockets[0].readyState = FakeWebSocket.OPEN;
  sockets[0].onopen();
  assert.equal(app.connectionLabel, "Disconnect");
  app.message = '{"command":"graph","args":["list"]}';
  app.send();
  assert.equal(sockets[0].sent, '{"command":"graph","args":["list"]}');
  assert.equal(app.message, "");
  sockets[0].onmessage({ data: "demo" });
  assert.equal(app.events.at(-1).text, "demo");
  assert.equal(app.events.at(-1).kind, "received");
  app.toggleConnection();
  assert.equal(app.status, "closing");
  assert.equal(sockets[0].closed, true);
  sockets[0].onclose();
  assert.equal(app.status, "disconnected");
});

test("displays newest events first without changing event history", () => {
  const { app, sockets, FakeWebSocket } = createConsole();
  app.connect();
  sockets[0].readyState = FakeWebSocket.OPEN;
  sockets[0].onopen();
  app.message = "hello";
  app.send();
  sockets[0].onmessage({ data: "reply" });
  assert.deepEqual(
    Array.from(app.newestEvents, (event) => event.text),
    ["reply", "hello", "Connected"]
  );
  assert.deepEqual(
    Array.from(app.events, (event) => event.text),
    ["Connected", "hello", "reply"]
  );
  app.events = [];
  assert.equal(app.newestEvents.length, 0);
});

test("reports invalid URLs and failed sends without losing input", () => {
  const { app, sockets, FakeWebSocket } = createConsole();
  app.url = "invalid";
  app.connect();
  assert.match(app.error, /Invalid WebSocket URL/);
  assert.equal(app.status, "disconnected");
  app.url = "ws://localhost:9091/socket";
  app.connect();
  sockets[0].readyState = FakeWebSocket.OPEN;
  sockets[0].onopen();
  sockets[0].send = () => { throw new Error("send failed"); };
  app.message = "hello";
  app.send();
  assert.match(app.error, /send failed/);
  assert.equal(app.message, "hello");
  sockets[0].onerror();
  assert.match(app.error, /WebSocket error/);
});

test("sends whitespace-separated commands as JSON", () => {
  const { app, sockets, FakeWebSocket } = createConsole();
  app.connect();
  sockets[0].readyState = FakeWebSocket.OPEN;
  sockets[0].onopen();

  app.commandText = "  graph  node\tadd  33  ";
  app.sendCommand();
  assert.deepEqual(JSON.parse(sockets[0].sent), {
    command: "graph", args: ["node", "add", "33"],
  });
  assert.equal(app.commandText, "");
  app.commandText = "ping";
  app.sendCommand();
  assert.deepEqual(JSON.parse(sockets[0].sent), {
    command: "ping", args: [],
  });
  app.commandText = "  ";
  app.sendCommand();
  assert.match(app.error, /Enter a command/);
  app.commandText = "graph list";
  sockets[0].send = () => { throw new Error("send failed"); };
  app.sendCommand();
  assert.match(app.error, /send failed/);
  assert.equal(app.commandText, "graph list");
});

test("canned actions send JSON with optional IDs", () => {
  const { app, sockets, FakeWebSocket } = createConsole();
  app.connect();
  sockets[0].readyState = FakeWebSocket.OPEN;
  sockets[0].onopen();
  app.message = "unfinished draft";

  app.createGraph();
  assert.deepEqual(JSON.parse(sockets[0].sent), {
    command: "graph", args: ["init"],
  });
  app.graphId = " demo ";
  app.createGraph();
  assert.deepEqual(JSON.parse(sockets[0].sent), {
    command: "graph", args: ["init", "demo"],
  });
  app.nodeGraphId = " demo ";
  app.createNode();
  assert.deepEqual(JSON.parse(sockets[0].sent), {
    command: "graph", args: ["node", "add", "demo"],
  });
  app.nodeId = " node A ";
  app.createNode();
  assert.deepEqual(JSON.parse(sockets[0].sent), {
    command: "graph", args: ["node", "add", "demo", "node A"],
  });
  assert.equal(app.message, "unfinished draft");
  app.nodeGraphId = " ";
  app.graphId = "";
  app.createNode();
  assert.match(app.error, /graph ID/);
});

test("node and edge forms default to graph ID and allow overrides", () => {
  const { app, sockets, FakeWebSocket } = createConsole();
  app.toggleConnection();
  sockets[0].readyState = FakeWebSocket.OPEN;
  sockets[0].onopen();
  app.graphId = " first ";
  app.nodeId = "n";
  app.edgeSource = "a";
  app.edgeDestination = "b";
  for (const [method, args] of [
    ["createNode", ["node", "add", "first", "n"]],
    ["deleteNode", ["node", "del", "first", "n"]],
    ["createEdge", ["edge", "create", "first", "a", "b"]],
    ["deleteEdge", ["edge", "del", "first", "a_b"]],
  ]) {
    app[method]();
    assert.deepEqual(JSON.parse(sockets[0].sent).args, args);
  }
  app.nodeGraphId = "override";
  app.graphId = "second";
  app.createNode();
  assert.equal(JSON.parse(sockets[0].sent).args[2], "override");
  app.createEdge();
  assert.equal(JSON.parse(sockets[0].sent).args[2], "second");
  app.nodeGraphId = "";
  app.edgeGraphId = "other";
  app.deleteNode();
  assert.equal(JSON.parse(sockets[0].sent).args[2], "second");
  app.deleteEdge();
  assert.equal(JSON.parse(sockets[0].sent).args[2], "other");
});

test("list and delete actions send JSON with required IDs", () => {
  const { app, sockets, FakeWebSocket } = createConsole();
  app.connect();
  sockets[0].readyState = FakeWebSocket.OPEN;
  sockets[0].onopen();
  app.commandText = "graph list";
  app.sendCommand();
  assert.deepEqual(JSON.parse(sockets[0].sent), {
    command: "graph", args: ["list"],
  });
  app.deleteGraph();
  assert.match(app.error, /graph ID/);
  assert.deepEqual(JSON.parse(sockets[0].sent).args, ["list"]);
  app.graphId = " demo ";
  app.deleteGraph();
  assert.deepEqual(JSON.parse(sockets[0].sent), {
    command: "graph", args: ["delete", "demo"],
  });
  app.nodeGraphId = " demo ";
  app.deleteNode();
  assert.match(app.error, /node ID/);
  assert.deepEqual(JSON.parse(sockets[0].sent).args, ["delete", "demo"]);
  app.nodeId = " node A ";
  app.deleteNode();
  assert.deepEqual(JSON.parse(sockets[0].sent), {
    command: "graph", args: ["node", "del", "demo", "node A"],
  });
});

test("remaining graph and edge actions send JSON", () => {
  const { app, sockets, FakeWebSocket } = createConsole();
  app.connect();
  sockets[0].readyState = FakeWebSocket.OPEN;
  sockets[0].onopen();
  app.graphHelp();
  assert.deepEqual(JSON.parse(sockets[0].sent), {
    command: "graph", args: ["help"],
  });
  app.graphAction("get");
  assert.match(app.error, /graph ID/);
  assert.deepEqual(JSON.parse(sockets[0].sent).args, ["help"]);
  app.graphId = " demo ";
  for (const action of ["get", "start", "stop"]) {
    app.graphAction(action);
    assert.deepEqual(JSON.parse(sockets[0].sent), {
      command: "graph", args: [action, "demo"],
    });
  }
  app.createEdge();
  assert.match(app.error, /both node IDs/);
  app.deleteEdge();
  assert.match(app.error, /both node IDs/);
  app.edgeGraphId = " demo ";
  app.edgeSource = " A ";
  app.deleteEdge();
  assert.match(app.error, /both node IDs/);
  app.edgeDestination = " B ";
  app.createEdge();
  assert.deepEqual(JSON.parse(sockets[0].sent), {
    command: "graph", args: ["edge", "create", "demo", "A", "B"],
  });
  app.deleteEdge();
  assert.deepEqual(JSON.parse(sockets[0].sent), {
    command: "graph", args: ["edge", "del", "demo", "A_B"],
  });
});

test("sends a command to the real server", {
  skip: !process.env.UI_TEST_WS_URL,
}, async () => {
  const { app } = createConsole(WebSocket);
  app.url = process.env.UI_TEST_WS_URL;
  app.connect();
  try {
    await waitFor(() => app.status === "connected");
    app.message = '{"command":"ping"}';
    app.send();
    await waitFor(() => app.events.some((event) => event.text === "pong"));
    assert.equal(app.events.at(-1).kind, "received");

    app.createGraph();
    await waitFor(() => app.events.some(
      (event) => event.kind === "received" && event.text.includes('"uuid"')
    ));
    const graph = JSON.parse(app.events.find(
      (event) => event.kind === "received" && event.text.includes('"uuid"')
    ).text);
    app.graphId = graph.uuid;
    app.createNode();
    await waitFor(() => app.events.some(
      (event) => event.kind === "received" && event.text === "true"
    ));
    app.message = JSON.stringify({
      command: "graph", args: ["get", graph.uuid],
    });
    app.send();
    await waitFor(() => app.events.filter(
      (event) => event.kind === "received" && event.text.includes('"uuid"')
    ).length === 2);
    const snapshot = JSON.parse(app.events.at(-1).text);
    assert.equal(snapshot.uuid, graph.uuid);
    assert.equal(snapshot.nodes.length, 1);
    assert.match(snapshot.nodes[0], /^n_/);
    const request = async (action) => {
      const received = () => app.events.filter(
        (event) => event.kind === "received"
      );
      const count = received().length;
      action();
      await waitFor(() => received().length > count);
      return received()[count].text;
    };
    app.graphId = graph.uuid;
    const help = await request(() => app.graphHelp());
    assert.match(help, /edge/);
    app.edgeSource = snapshot.nodes[0];
    app.edgeDestination = snapshot.nodes[0];
    assert.equal(await request(() => app.createEdge()), "true");
    const withEdge = JSON.parse(await request(() => app.graphAction("get")));
    assert.deepEqual(withEdge.edges, [
      `${snapshot.nodes[0]}_${snapshot.nodes[0]}`,
    ]);
    assert.equal(await request(() => app.deleteEdge()), "true");
    const withoutEdge = JSON.parse(await request(() => app.graphAction("get")));
    assert.deepEqual(withoutEdge.edges, []);
    assert.equal(
      JSON.parse(await request(() => app.graphAction("start"))).ok, true
    );
    assert.equal(
      JSON.parse(await request(() => app.graphAction("stop"))).ok, true
    );
    app.nodeId = snapshot.nodes[0];
    app.deleteNode();
    await waitFor(() => app.events.filter(
      (event) => event.kind === "received" && event.text === "true"
    ).length === 4);
    app.message = JSON.stringify({
      command: "graph", args: ["get", graph.uuid],
    });
    app.send();
    await waitFor(() => app.events.filter(
      (event) => event.kind === "received" && event.text.includes('"uuid"')
    ).length === 7);
    assert.deepEqual(JSON.parse(app.events.at(-1).text).nodes, []);

    app.listGraphs();
    await waitFor(() => app.events.some(
      (event) => event.kind === "received" && event.text === graph.uuid
    ));
    app.graphId = graph.uuid;
    app.deleteGraph();
    await waitFor(() => app.events.filter(
      (event) => event.kind === "received" && event.text.includes('"ok"')
    ).length === 3);
    assert.equal(JSON.parse(app.events.at(-1).text).ok, true);
  } finally {
    app.disconnect();
    await waitFor(() => app.status === "disconnected");
  }
});
