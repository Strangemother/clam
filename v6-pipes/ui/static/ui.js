/* global Vue */

if (typeof Vue === "undefined") {
  document.getElementById("vue-error").hidden = false;
  throw new Error("Vue could not be loaded");
}

let socket = null;
let nextEventId = 0;

Vue.createApp({
  delimiters: ["[[", "]]"],
  data() {
    const protocol = location.protocol === "https:" ? "wss:" : "ws:";
    const codespace = location.hostname.match(
      /^(.+)-\d+\.app\.github\.dev$/i
    );
    const host = codespace
      ? `${codespace[1]}-9091.app.github.dev`
      : `${location.hostname}:9091`;
    return {
      url: `${protocol}//${host}/socket`,
      status: "disconnected",
      error: "",
      message: "",
      commandText: "",
      graphId: "",
      nodeGraphId: "",
      nodeId: "",
      edgeGraphId: "",
      edgeSource: "",
      edgeDestination: "",
      events: [],
    };
  },
  computed: {
    newestEvents() {
      return [...this.events].reverse();
    },
    connectionLabel() {
      return {
        disconnected: "Connect",
        connecting: "Connecting",
        connected: "Disconnect",
        closing: "Disconnecting",
      }[this.status];
    },
    effectiveNodeGraphId() {
      return this.nodeGraphId.trim() || this.graphId.trim();
    },
    effectiveEdgeGraphId() {
      return this.edgeGraphId.trim() || this.graphId.trim();
    },
  },
  methods: {
    addEvent(kind, text) {
      this.events.push({
        id: nextEventId++,
        time: new Date().toLocaleTimeString(),
        kind,
        text,
      });
    },
    toggleConnection() {
      if (this.status === "disconnected") this.connect();
      else if (this.status === "connected") this.disconnect();
    },
    connect() {
      if (this.status !== "disconnected") return;
      this.error = "";
      try {
        socket = new WebSocket(this.url);
      } catch (error) {
        this.error = `Invalid WebSocket URL: ${error.message}`;
        return;
      }
      this.status = "connecting";
      socket.onopen = () => {
        this.status = "connected";
        this.addEvent("system", "Connected");
      };
      socket.onmessage = (event) => {
        this.addEvent("received", event.data);
      };
      socket.onerror = () => {
        this.error = "WebSocket error. Check the URL and server.";
      };
      socket.onclose = () => {
        this.status = "disconnected";
        socket = null;
        this.addEvent("system", "Disconnected");
      };
    },
    disconnect() {
      if (!socket || this.status === "closing") return;
      this.status = "closing";
      socket.close();
    },
    send() {
      if (this.sendMessage(this.message)) this.message = "";
    },
    sendCommand() {
      const text = this.commandText.trim();
      if (!text) {
        this.error = "Enter a command before sending.";
        return;
      }
      const [command, ...args] = text.split(/\s+/);
      if (this.sendMessage(JSON.stringify({ command, args }))) {
        this.commandText = "";
      }
    },
    listGraphs() {
      this.sendMessage(JSON.stringify({ command: "graph", args: ["list"] }));
    },
    graphHelp() {
      this.sendMessage(JSON.stringify({ command: "graph", args: ["help"] }));
    },
    graphAction(action) {
      const graphId = this.graphId.trim();
      if (!graphId) {
        this.error = "Enter a graph ID.";
        return;
      }
      this.sendMessage(JSON.stringify({
        command: "graph", args: [action, graphId],
      }));
    },
    createGraph() {
      const args = ["init"];
      if (this.graphId.trim()) args.push(this.graphId.trim());
      this.sendMessage(JSON.stringify({ command: "graph", args }));
    },
    deleteGraph() {
      const graphId = this.graphId.trim();
      if (!graphId) {
        this.error = "Enter a graph ID before deleting a graph.";
        return;
      }
      this.sendMessage(JSON.stringify({
        command: "graph", args: ["delete", graphId],
      }));
    },
    createNode() {
      const graphId = this.effectiveNodeGraphId;
      if (!graphId) {
        this.error = "Enter a graph ID before creating a node.";
        return;
      }
      const args = ["node", "add", graphId];
      if (this.nodeId.trim()) args.push(this.nodeId.trim());
      this.sendMessage(JSON.stringify({ command: "graph", args }));
    },
    deleteNode() {
      const graphId = this.effectiveNodeGraphId;
      const nodeId = this.nodeId.trim();
      if (!graphId || !nodeId) {
        this.error = "Enter a graph ID and node ID before deleting a node.";
        return;
      }
      this.sendMessage(JSON.stringify({
        command: "graph", args: ["node", "del", graphId, nodeId],
      }));
    },
    createEdge() {
      const graphId = this.effectiveEdgeGraphId;
      const source = this.edgeSource.trim();
      const destination = this.edgeDestination.trim();
      if (!graphId || !source || !destination) {
        this.error = "Enter a graph ID and both node IDs to create an edge.";
        return;
      }
      this.sendMessage(JSON.stringify({
        command: "graph",
        args: ["edge", "create", graphId, source, destination],
      }));
    },
    deleteEdge() {
      const graphId = this.effectiveEdgeGraphId;
      const source = this.edgeSource.trim();
      const destination = this.edgeDestination.trim();
      if (!graphId || !source || !destination) {
        this.error = "Enter a graph ID and both node IDs to delete an edge.";
        return;
      }
      this.sendMessage(JSON.stringify({
        command: "graph", args: ["edge", "del", graphId,
          `${source}_${destination}`],
      }));
    },
    sendMessage(message) {
      if (!socket || socket.readyState !== WebSocket.OPEN) {
        this.error = "Connect to the WebSocket server before sending.";
        return false;
      }
      if (!message.trim()) return false;
      try {
        socket.send(message);
      } catch (error) {
        this.error = `Unable to send message: ${error.message}`;
        return false;
      }
      this.addEvent("sent", message);
      this.error = "";
      return true;
    },
  },
}).mount("#app");
