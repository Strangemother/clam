import asyncio
from contextlib import redirect_stdout
from io import StringIO
import json
import multiprocessing
import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

import app
from machine import Machine
from machine import tools
from machine.tools import graph
from machine.tools.graph import GraphProcess
from play import graph_example_alt_mode
from play import graph_example_extra_params
from play import graph_example_json_mode


class GraphBoxTests(unittest.TestCase):
    def setUp(self):
        self.box = graph.GraphBox()

    def test_create_list_get_and_delete(self):
        first = self.box.init(uuid="g_0")
        named = self.box.init("demo")
        self.assertEqual(
            first.to_dict(),
            {"uuid": "g_0", "ticks": 0, "nodes": [], "edges": []},
        )
        self.assertEqual(self.box.list(), ["g_0", "demo"])
        self.assertIs(self.box.get("g_0"), first)
        self.assertIs(self.box.get("demo"), named)
        self.assertIsNone(self.box.get("missing"))
        self.assertTrue(self.box.delete("demo"))
        self.assertIsNone(self.box.get("demo"))
        self.assertEqual(self.box.list(), ["g_0"])

    def test_init_accepts_positional_and_keyword_arguments(self):
        positional = self.box.init("positional", start=False, label="pos")
        keyword = self.box.init(uuid="keyword", start=True, label="kw")
        self.assertEqual(positional.uuid, "positional")
        self.assertFalse(positional.running)
        self.assertEqual(positional.label, "pos")
        self.assertEqual(keyword.uuid, "keyword")
        self.assertTrue(keyword.running)
        self.assertEqual(keyword.label, "kw")

    def test_graph_clock_controls_and_step(self):
        item = self.box.init("demo", start=True)
        self.assertTrue(item.running)
        self.assertTrue(self.box.stop("demo"))
        self.assertFalse(item.running)
        self.box.step_tick(3)
        self.assertEqual(item.ticks, 0)
        self.assertTrue(self.box.start("demo"))
        self.assertTrue(item.running)
        self.box.step_tick(3)
        self.assertEqual(item.ticks, 3)
        self.assertTrue(self.box.stop("demo"))
        self.assertFalse(item.running)

    def test_clock_commands_reject_missing_graph(self):
        with self.assertRaisesRegex(ValueError, "Graph does not exist: missing"):
            self.box.start("missing")
        with self.assertRaisesRegex(ValueError, "Graph does not exist: missing"):
            self.box.stop("missing")

    def test_generated_id_does_not_overwrite_existing_graph(self):
        first = self.box.init()
        existing = self.box.init()
        self.box.delete(first.uuid)
        created = self.box.init()
        self.assertIs(self.box.get(existing.uuid), existing)
        self.assertIs(self.box.get(created.uuid), created)
        self.assertNotEqual(created.uuid, existing.uuid)

    def test_duplicate_named_id_does_not_overwrite_existing_graph(self):
        existing = self.box.init("demo")
        with self.assertRaisesRegex(ValueError, "Graph exists"):
            self.box.init("demo")
        self.assertIs(self.box.get("demo"), existing)


class GraphJSONEncoderTests(unittest.TestCase):
    def test_graphs_use_to_dict_even_when_nested(self):
        class CustomGraph(graph.Graph):
            def to_dict(self):
                return {
                    "id": self.uuid,
                    "nested": graph.Graph(uuid="child"),
                }

        data = {
            "graphs": [
                CustomGraph(uuid="parent"),
                graph.Graph(uuid="second"),
            ]
        }
        encoded = json.dumps(data, cls=graph.GraphJSONEncoder)
        self.assertEqual(
            json.loads(encoded),
            {"graphs": [
                {
                    "id": "parent",
                    "nested": {
                        "uuid": "child", "ticks": 0,
                        "nodes": [], "edges": [],
                    },
                },
                {"uuid": "second", "ticks": 0, "nodes": [], "edges": []},
            ]},
        )

    def test_unsupported_objects_still_raise_type_error(self):
        with self.assertRaises(TypeError):
            json.dumps(object(), cls=graph.GraphJSONEncoder)


class GraphCommandTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.worker = await GraphProcess().__aenter__()
        self.addAsyncCleanup(self.worker.__aexit__, None, None, None)
        self.machine = Machine(graph)
        self.machine.graph_process = self.worker
        self.socket = Mock()
        self.socket.send = AsyncMock()
        self.command = graph.GraphCommand(self.machine, self.socket, {})

    async def test_help_and_graph_lifecycle(self):
        await self.command.run("?")
        commands = self.socket.send.await_args.args[0].split(", ")
        self.assertEqual(
            set(commands),
            {
                "delete", "edge", "get", "help", "init", "list", "node",
                "start", "stop",
            },
        )
        self.socket.send.reset_mock()

        await self.command.run("init", "demo")
        self.assertEqual(
            json.loads(self.socket.send.await_args.args[0]),
            {"uuid": "demo", "ticks": 0, "nodes": [], "edges": []},
        )
        for args in (
            ("node", "add", "demo", "node-1"),
            ("node", "del", "demo", "node-1"),
            ("edge", "create", "demo", "node-1", "node-2"),
            ("edge", "del", "demo", "edge-1"),
        ):
            await self.command.run(*args)
            self.assertIs(json.loads(self.socket.send.await_args.args[0]), True)
        await self.command.run("start", "demo")
        self.assertEqual(
            json.loads(self.socket.send.await_args.args[0]),
            {"uuid": "demo", "ok": True},
        )
        await self.command.run("stop", "demo")
        self.assertEqual(
            json.loads(self.socket.send.await_args.args[0]),
            {"uuid": "demo", "ok": True},
        )
        await self.command.run("list")
        self.assertEqual(self.socket.send.await_args.args[0], "demo")
        await self.command.run("get", "demo")
        snapshot = json.loads(self.socket.send.await_args.args[0])
        self.assertEqual(snapshot["uuid"], "demo")
        self.assertGreater(snapshot["ticks"], 0)
        await self.command.run("delete", "demo")
        self.assertEqual(
            json.loads(self.socket.send.await_args.args[0]),
            {"uuid": "demo", "ok": True},
        )
        await self.command.run("get", "demo")
        self.assertEqual(json.loads(self.socket.send.await_args.args[0]), None)

    @unittest.expectedFailure
    async def test_unknown_graph_command_reports_an_error_to_client(self):
        await self.command.run("unknown")
        self.socket.send.assert_awaited()

    async def test_graph_commands_through_websocket(self):
        machine = self.machine
        machine.broadcast_mode = False
        with patch.object(app, "m", machine):
            async with serve(
                app.handle_connection, "127.0.0.1", 0,
                process_request=app.process_request,
            ) as server:
                port = server.sockets[0].getsockname()[1]
                async with connect(f"ws://127.0.0.1:{port}/socket") as socket:
                    await socket.send("/alt-mode")
                    self.assertEqual(
                        await asyncio.wait_for(socket.recv(), 1), "/alt-mode"
                    )
                    await socket.send("/graph init g_0")
                    response = await asyncio.wait_for(socket.recv(), 1)
                    self.assertEqual(json.loads(response)["uuid"], "g_0")
                    await socket.send("/graph start g_0")
                    response = await asyncio.wait_for(socket.recv(), 1)
                    self.assertEqual(
                        json.loads(response), {"uuid": "g_0", "ok": True}
                    )
                    await socket.send("/graph stop g_0")
                    response = await asyncio.wait_for(socket.recv(), 1)
                    self.assertEqual(
                        json.loads(response), {"uuid": "g_0", "ok": True}
                    )
                    await socket.send("/graph delete g_0")
                    response = await asyncio.wait_for(socket.recv(), 1)
                    self.assertEqual(
                        json.loads(response), {"uuid": "g_0", "ok": True}
                    )
                    await socket.send("/graph init demo")
                    response = await asyncio.wait_for(socket.recv(), 1)
                    self.assertEqual(
                        json.loads(response),
                        {
                            "uuid": "demo", "ticks": 0,
                            "nodes": [], "edges": [],
                        },
                    )
                    await socket.send("/graph start demo")
                    response = await asyncio.wait_for(socket.recv(), 1)
                    self.assertEqual(
                        json.loads(response), {"uuid": "demo", "ok": True}
                    )
                    await socket.send(
                        '{"command":"graph","args":["get","demo"]}'
                    )
                    response = await asyncio.wait_for(socket.recv(), 1)
                    snapshot = json.loads(response)
                    self.assertEqual(snapshot["uuid"], "demo")
                    self.assertGreater(snapshot["ticks"], 0)
                    await socket.send("/graph delete demo")
                    response = await asyncio.wait_for(socket.recv(), 1)
                    self.assertEqual(
                        json.loads(response), {"uuid": "demo", "ok": True}
                    )

                    await socket.send("/graph get")
                    error = await asyncio.wait_for(socket.recv(), 1)
                    self.assertIn("Error occurred:", error)
                    await socket.send("/graph list")
                    self.assertEqual(
                        await asyncio.wait_for(socket.recv(), 1), ""
                    )

    async def test_graph_example_script_runs_commands(self):
        machine = self.machine
        machine.broadcast_mode = False
        with patch.object(app, "m", machine):
            async with serve(
                app.handle_connection, "127.0.0.1", 0,
                process_request=app.process_request,
            ) as server:
                port = server.sockets[0].getsockname()[1]
                output = StringIO()
                with redirect_stdout(output):
                    await graph_example_alt_mode.play(
                        f"ws://127.0.0.1:{port}/socket",
                        sequence=(
                            ("/graph init demo", 0),
                            ("/graph start demo", 0),
                            ("/graph stop demo", 0),
                            ("/graph get demo", 0),
                        ),
                    )

        transcript = output.getvalue()
        self.assertIn("Response: /alt-mode", transcript)
        self.assertIn(
            'Response: {"uuid": "demo", "ticks": 0, "nodes": [], "edges": []}',
            transcript,
        )
        self.assertEqual(
            transcript.count('Response: {"uuid": "demo", "ok": true}'), 2
        )
        self.assertIn("Disconnected", transcript)

    async def test_json_kwargs_reach_graph_init_through_websocket(self):
        machine = self.machine
        machine.broadcast_mode = False
        with patch.object(app, "m", machine):
            async with serve(
                app.handle_connection, "127.0.0.1", 0,
                process_request=app.process_request,
            ) as server:
                port = server.sockets[0].getsockname()[1]
                async with connect(f"ws://127.0.0.1:{port}/socket") as socket:
                    await socket.send(json.dumps({
                        "command": "graph",
                        "args": ["init"],
                        "kwargs": {
                            "uuid": "keyword-graph",
                            "start": False,
                            "label": "from-json",
                        },
                    }))
                    response = json.loads(
                        await asyncio.wait_for(socket.recv(), 1)
                    )
                    self.assertEqual(response["uuid"], "keyword-graph")

        created = await self.worker.request("get", "keyword-graph")
        self.assertFalse(created.running)
        self.assertEqual(created.label, "from-json")

    async def test_json_graph_example_runs_without_alt_mode(self):
        machine = self.machine
        machine.broadcast_mode = False
        with patch.object(app, "m", machine):
            async with serve(
                app.handle_connection, "127.0.0.1", 0,
                process_request=app.process_request,
            ) as server:
                port = server.sockets[0].getsockname()[1]
                output = StringIO()
                with redirect_stdout(output):
                    await graph_example_json_mode.play(
                        f"ws://127.0.0.1:{port}/socket",
                        sequence=(
                            ({"command": "graph", "args": ["init", "demo"]}, 0),
                            ({"command": "graph", "args": ["node", "add", "demo", "n_0"]}, 0),
                            ({"command": "graph", "args": ["edge", "create", "demo", "n_0", "n_1"]}, 0),
                            ({"command": "graph", "args": ["node", "del", "demo", "n_0"]}, 0),
                            ({"command": "graph", "args": ["edge", "del", "demo", "e_0"]}, 0),
                        ),
                    )

        transcript = output.getvalue()
        self.assertNotIn("/alt-mode", transcript)
        self.assertIn(
            'Response: {"uuid": "demo", "ticks": 0, "nodes": [], "edges": []}',
            transcript,
        )
        self.assertEqual(transcript.count("Response: true"), 4)


class GraphProcessTests(unittest.IsolatedAsyncioTestCase):
    async def test_request_passes_args_and_kwargs(self):
        async with GraphProcess() as worker:
            positional = await worker.request(
                "init", "positional", start=False, label="pos"
            )
            keyword = await worker.request(
                "init", uuid="keyword", start=True, label="kw"
            )
            self.assertEqual(positional.uuid, "positional")
            self.assertFalse(positional.running)
            self.assertEqual(positional.label, "pos")
            self.assertEqual(keyword.uuid, "keyword")
            self.assertTrue(keyword.running)
            self.assertEqual(keyword.label, "kw")

    async def test_process_ticks_independently_and_stops_with_owner(self):
        async with GraphProcess() as worker:
            pid = worker.process.pid
            self.assertNotEqual(pid, os.getpid())
            created = await worker.request("init", "demo")
            self.assertIsInstance(created, graph.Graph)
            self.assertEqual((created.uuid, created.ticks), ("demo", 0))
            await worker.request("start", "demo")
            first = await worker.request("get", "demo")
            await asyncio.sleep(0.05)
            second = await worker.request("get", "demo")
            self.assertIsInstance(first, graph.Graph)
            self.assertIsInstance(second, graph.Graph)
            self.assertGreater(second.ticks, first.ticks)
            self.assertGreater(second.ticks, 1000)
        self.assertNotIn(
            pid, [child.pid for child in multiprocessing.active_children()]
        )

    async def test_server_reports_unexpected_worker_exit(self):
        machine = Machine(graph)
        with (
            patch.object(app, "m", machine),
            patch.object(app.log, "info") as info,
        ):
            task = asyncio.create_task(app.run(0))
            try:
                for _ in range(500):
                    if info.called:
                        break
                    await asyncio.sleep(0.01)
                self.assertTrue(info.called)
                machine.graph_process.process.terminate()
                with self.assertRaisesRegex(RuntimeError, "exited unexpectedly"):
                    await asyncio.wait_for(task, 3)
                self.assertIsNone(machine.graph_process)
            finally:
                if not task.done():
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await task

    async def test_concurrent_requests_get_their_own_responses(self):
        async with GraphProcess() as worker:
            results = await asyncio.gather(
                *(worker.request("init", name) for name in ("a", "b", "c"))
            )
            self.assertEqual(
                [result.uuid for result in results], ["a", "b", "c"]
            )
            with self.assertRaisesRegex(ValueError, "Graph exists"):
                await worker.request("init", "a")
            self.assertEqual(set(await worker.request("list")), {"a", "b", "c"})

    async def test_process_failure_is_reported(self):
        async with GraphProcess() as worker:
            worker.process.terminate()
            with self.assertRaisesRegex(RuntimeError, "exited unexpectedly"):
                await asyncio.wait_for(worker.wait(), 3)
            with self.assertRaisesRegex(RuntimeError, "disconnected"):
                await worker.request("list")

    async def test_server_owns_worker_and_routes_responses(self):
        machine = Machine(tools, graph)
        machine.broadcast_mode = False
        with (
            patch.object(app, "m", machine),
            patch.object(app.log, "info") as info,
        ):
            task = asyncio.create_task(app.run(0))
            try:
                for _ in range(500):
                    if info.called:
                        break
                    await asyncio.sleep(0.01)
                self.assertTrue(info.called)
                port = info.call_args.args[1]
                worker = machine.graph_process
                pid = worker.process.pid
                url = f"ws://127.0.0.1:{port}/socket"
                async with connect(url) as first, connect(url) as second:
                    for socket in (first, second):
                        await socket.send("/alt-mode")
                        self.assertEqual(await socket.recv(), "/alt-mode")
                    await first.send("/graph init demo")
                    created = json.loads(
                        await asyncio.wait_for(first.recv(), 1)
                    )
                    self.assertEqual(
                        created,
                        {
                            "uuid": "demo", "ticks": 0,
                            "nodes": [], "edges": [],
                        },
                    )
                    await first.send("/graph start demo")
                    await asyncio.wait_for(first.recv(), 1)
                    with self.assertRaises(asyncio.TimeoutError):
                        await asyncio.wait_for(second.recv(), 0.1)
                    await second.send("/graph get demo")
                    snapshot = json.loads(
                        await asyncio.wait_for(second.recv(), 1)
                    )
                    self.assertGreater(snapshot["ticks"], 1000)
                    await first.send("/graph init demo")
                    error = await asyncio.wait_for(first.recv(), 1)
                    self.assertIn("Graph exists", error)
                    await first.send("/ping")
                    self.assertEqual(
                        await asyncio.wait_for(first.recv(), 1), "pong"
                    )
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
            self.assertIsNone(machine.graph_process)
            self.assertNotIn(
                pid, [child.pid for child in multiprocessing.active_children()]
            )

    async def test_graph_send_reaches_connected_websocket_client(self):
        machine = Machine(tools, graph)
        machine.broadcast_mode = False
        with (
            patch.object(app, "m", machine),
            patch.object(app.log, "info") as info,
        ):
            task = asyncio.create_task(app.run(0))
            try:
                for _ in range(500):
                    if info.called:
                        break
                    await asyncio.sleep(0.01)
                self.assertTrue(info.called)
                port = info.call_args.args[1]
                async with connect(
                    f"ws://127.0.0.1:{port}/socket"
                ) as socket:
                    await machine.graph_process.request(
                        "init",
                        uuid="event-source",
                        start=True,
                        ticks=9_999_999,
                    )
                    message = await asyncio.wait_for(socket.recv(), 1)
                    self.assertEqual(
                        json.loads(message), {"ticks": 10_000_000}
                    )
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
