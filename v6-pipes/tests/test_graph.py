import asyncio
from contextlib import redirect_stdout
from io import StringIO
import json
import multiprocessing
import os
import subprocess
import sys
import unittest
from unittest.mock import AsyncMock, Mock, patch

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

import app
from machine import Machine
from machine import tools
from machine.tools import graph
from machine.tools.graph import GraphProcess
from machine.tools.graph.graph import ArgsKwargs
from play import graph_example_alt_mode
from play import graph_example_extra_params
from play import graph_example_json_mode
from play import graph_example_strings
from play import graph_example_strings_socket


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


class GraphExecutionTests(unittest.TestCase):
    def setUp(self):
        self.graph = graph.Graph(uuid="demo")

    def test_events_advance_one_edge_per_tick_and_are_consumed(self):
        first = Mock()
        second = Mock()
        third = Mock()
        first.execute.return_value = "first result"
        second.execute.return_value = "second result"
        third.execute.return_value = None
        self.graph.nodes = {"a": first, "b": second, "c": third}
        self.graph.run_create_edge("a", "b")
        self.graph.run_create_edge("b", "c")

        self.graph.run_execute_node("a")
        self.graph.run_step_tick()
        second.execute.assert_called_once_with("first result")
        third.execute.assert_not_called()
        self.graph.run_step_tick()
        third.execute.assert_called_once_with("second result")
        self.graph.run_step_tick()
        second.execute.assert_called_once()
        third.execute.assert_called_once()

    def test_leaf_results_are_handled_once_on_the_next_step(self):
        source, leaf = Mock(), Mock()
        result = ArgsKwargs(1, foo="bar")
        source.execute.side_effect = ["first", "second"]
        leaf.execute.side_effect = [result, "other"]
        self.graph.nodes = {"a": source, "b": leaf}
        self.graph.run_create_edge("a", "b")
        self.graph.on_leaf_event = Mock()

        self.graph.run_execute_node("a")
        self.graph.run_execute_node("a")
        self.graph.run_step_tick()
        self.graph.on_leaf_event.assert_not_called()
        self.graph.run_step_tick()
        self.assertEqual(
            self.graph.on_leaf_event.call_args_list,
            [unittest.mock.call("b", result), unittest.mock.call("b", "other")],
        )
        self.graph.run_step_tick()
        self.assertEqual(self.graph.on_leaf_event.call_count, 2)

    def test_removed_edge_leaves_pending_result_at_leaf(self):
        source = Mock()
        source.execute.return_value = "event"
        self.graph.nodes = {"a": source}
        self.graph.run_create_edge("a", "b")
        self.graph.on_leaf_event = Mock()

        self.graph.run_execute_node("a")
        self.graph.run_remove_edge("a_b")
        self.graph.run_step_tick()
        self.graph.on_leaf_event.assert_called_once_with("a", "event")

    def test_multiple_events_fan_out_and_unpack_arguments(self):
        source = Mock()
        source.execute.side_effect = [
            ArgsKwargs(1, foo="first"),
            ArgsKwargs(2, foo="second"),
        ]
        left, right = Mock(), Mock()
        left.execute.return_value = None
        right.execute.return_value = None
        self.graph.nodes = {"a": source, "b": left, "c": right}
        self.graph.run_create_edge("a", "b")
        self.graph.run_create_edge("a", "c")

        self.graph.run_execute_node("a")
        self.graph.run_execute_node("a")
        self.graph.run_step_tick()
        for node in (left, right):
            self.assertEqual(node.execute.call_count, 2)
            node.execute.assert_any_call(1, foo="first")
            node.execute.assert_any_call(2, foo="second")

    def test_events_are_grouped_by_node_in_per_node_order(self):
        first, second, destination = Mock(), Mock(), Mock()
        first.execute.side_effect = ["a1", "a2"]
        second.execute.return_value = "b1"
        destination.execute.return_value = None
        self.graph.nodes = {"a": first, "b": second, "c": destination}
        self.graph.run_create_edge("a", "c")
        self.graph.run_create_edge("b", "c")

        for node in ("a", "b", "a"):
            self.graph.run_execute_node(node)
        self.assertEqual(self.graph.step_data["a"], ["a1", "a2"])
        self.graph.run_step_tick()
        self.assertEqual(
            [call.args[0] for call in destination.execute.call_args_list],
            ["a1", "a2", "b1"],
        )
        self.assertEqual(dict(self.graph.step_data), {})

    def test_self_loop_processes_once_per_step(self):
        node = Mock()
        node.execute.return_value = "value"
        self.graph.nodes = {"a": node}
        self.graph.run_create_edge("a", "a")
        self.graph.run_execute_node("a")
        for expected in (2, 3, 4):
            self.graph.run_step_tick()
            self.assertEqual(node.execute.call_count, expected)

    def test_recreating_edge_does_not_duplicate_or_reorder_delivery(self):
        source, left, right = Mock(), Mock(), Mock()
        source.execute.return_value = "event"
        left.execute.return_value = None
        right.execute.return_value = None
        self.graph.nodes = {"a": source, "b": left, "c": right}
        self.graph.run_create_edge("a", "b")
        self.graph.run_create_edge("a", "c")
        self.graph.run_create_edge("a", "b")

        calls = Mock()
        calls.attach_mock(left.execute, "left")
        calls.attach_mock(right.execute, "right")
        self.graph.run_execute_node("a")
        self.graph.run_step_tick()
        self.assertEqual(
            [call[0] for call in calls.mock_calls], ["left", "right"]
        )

    def test_delivery_uses_edge_graph_without_scanning_edges(self):
        source, destination = Mock(), Mock()
        source.execute.return_value = "event"
        destination.execute.return_value = None
        self.graph.nodes = {"a": source, "b": destination}
        self.graph.run_create_edge("a", "b")
        self.graph.edges = Mock()
        self.graph.edges.values.side_effect = AssertionError("scanned edges")

        self.graph.run_execute_node("a")
        self.graph.run_step_tick()
        destination.execute.assert_called_once_with("event")

    def test_replaced_edge_key_does_not_leave_stale_route(self):
        old_source, new_source, destination = Mock(), Mock(), Mock()
        old_source.execute.return_value = "old"
        new_source.execute.return_value = "new"
        destination.execute.return_value = None
        self.graph.nodes = {
            "a_b": old_source, "a": new_source, "b_c": destination,
        }
        self.graph.run_create_edge("a_b", "c")
        self.graph.run_create_edge("a", "b_c")

        self.graph.run_execute_node("a_b")
        self.graph.run_execute_node("a")
        self.graph.run_step_tick()
        destination.execute.assert_called_once_with("new")

    def test_missing_node_reports_error(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            self.graph.run_execute_node("missing")

    def test_node_and_opt_in_leaf_events(self):
        self.graph.emit_leaf_events = True
        self.graph.run_add_node("A")
        self.assertEqual(self.graph.run_execute_node("A"), "A")
        self.assertEqual(self.graph.run_execute_node("A", "start"), "start A")
        self.assertEqual(self.graph.run_step_tick(), (
            {"event": "leaf", "graph": "demo", "node": "A", "result": "A"},
            {
                "event": "leaf", "graph": "demo",
                "node": "A", "result": "start A",
            },
        ))

    def test_node_accepts_extra_args_and_kwargs(self):
        self.graph.run_add_node("A")
        self.assertEqual(
            self.graph.run_execute_node("A", "first", "extra", option=True),
            "first A",
        )
        self.assertEqual(
            self.graph.run_execute_node("A", text="keyword", option=True),
            "keyword A",
        )

    def test_remove_edge_updates_routing_and_is_idempotent(self):
        source, left, right = Mock(), Mock(), Mock()
        source.execute.return_value = "event"
        left.execute.return_value = None
        right.execute.return_value = None
        self.graph.nodes = {"a": source, "b": left, "c": right}
        self.graph.run_create_edge("a", "b")
        self.graph.run_create_edge("a", "c")
        self.graph.run_execute_node("a")

        self.assertTrue(self.graph.run_remove_edge("a_b"))
        self.assertTrue(self.graph.run_remove_edge("a_b"))
        self.assertNotIn("a_b", self.graph.edges)
        self.assertEqual(self.graph.edge_graph["a"], ["c"])
        self.graph.run_step_tick()
        left.execute.assert_not_called()
        right.execute.assert_called_once_with("event")
        self.assertTrue(self.graph.run_remove_edge("a_c"))
        self.assertNotIn("a", self.graph.edge_graph)

    def test_remove_node_cascades_and_discards_its_pending_results(self):
        source, target, other = Mock(), Mock(), Mock()
        source.execute.return_value = "source event"
        target.execute.return_value = "target event"
        other.execute.return_value = None
        self.graph.nodes = {"a": source, "b": target, "c": other}
        for a, b in (("a", "b"), ("b", "c"), ("b", "b"), ("a", "c")):
            self.graph.run_create_edge(a, b)
        self.graph.run_execute_node("a")
        self.graph.run_execute_node("b")

        self.assertTrue(self.graph.run_remove_node("b"))
        self.assertTrue(self.graph.run_remove_node("b"))
        self.assertNotIn("b", self.graph.nodes)
        self.assertNotIn("b", self.graph.step_data)
        self.assertEqual(list(self.graph.edges), ["a_c"])
        self.assertEqual(dict(self.graph.edge_graph), {"a": ["c"]})
        self.graph.run_step_tick()
        other.execute.assert_called_once_with("source event")
        self.graph.run_add_node("b")
        self.assertNotIn("b", self.graph.step_data)

    def test_removing_missing_node_leaves_unrelated_state_unchanged(self):
        self.graph.run_create_edge("missing", "a")
        self.assertTrue(self.graph.run_remove_node("missing"))
        self.assertEqual(list(self.graph.edges), ["missing_a"])
        self.assertEqual(dict(self.graph.edge_graph), {"missing": ["a"]})


class GraphStringExampleTests(unittest.TestCase):
    def test_branching_graph_reports_both_leaf_strings(self):
        output = StringIO()
        with redirect_stdout(output):
            graph_example_strings.main()
        leaves = [
            line for line in output.getvalue().splitlines()
            if line.startswith("Leaf event ")
        ]
        self.assertEqual(
            leaves, ['Leaf event from "C": A B C', 'Leaf event from "D": A B D']
        )

    def test_example_runs_directly_from_another_directory(self):
        project = os.path.dirname(os.path.dirname(__file__))
        script = os.path.join(project, "play", "graph_example_strings.py")
        result = subprocess.run(
            [sys.executable, "-I", script],
            cwd=os.path.dirname(__file__),
            capture_output=True,
            text=True,
            check=True,
        )
        leaves = [
            line for line in result.stdout.splitlines()
            if line.startswith("Leaf event ")
        ]
        self.assertEqual(
            leaves, ['Leaf event from "C": A B C', 'Leaf event from "D": A B D']
        )


class GraphStringSocketExampleTests(unittest.IsolatedAsyncioTestCase):
    async def test_example_uses_edited_connections(self):
        connections = (
            ("start", "middle"),
            ("middle", "left"),
            ("middle", "right"),
            ("left", "finish"),
            ("right", "finish"),
            ("middle", "end"),
            ("middle", "end"),
        )
        responses = [
            {"uuid": "demo"},
            *([True] * 12),
            {"uuid": "demo", "ok": True},
            "start",
            {
                "event": "leaf", "graph": "demo",
                "node": "finish", "result": "start middle left finish",
            },
            {
                "event": "leaf", "graph": "demo",
                "node": "end", "result": "start middle end",
            },
            {
                "event": "leaf", "graph": "demo",
                "node": "finish", "result": "start middle right finish",
            },
            {"uuid": "demo", "ok": True},
        ]
        socket = Mock()
        socket.send = AsyncMock()
        socket.recv = AsyncMock(side_effect=[json.dumps(r) for r in responses])
        connection = AsyncMock()
        connection.__aenter__.return_value = socket
        output = StringIO()
        with (
            patch.object(
                graph_example_strings_socket, "connections", connections
            ),
            patch.object(
                graph_example_strings_socket, "connect",
                return_value=connection,
            ),
            redirect_stdout(output),
        ):
            await graph_example_strings_socket.play(graph_id="demo")
        commands = [
            json.loads(call.args[0])["args"]
            for call in socket.send.await_args_list
        ]
        self.assertEqual(
            [c[3] for c in commands if c[:2] == ["node", "add"]],
            ["start", "middle", "left", "right", "finish", "end"],
        )
        self.assertEqual(
            [tuple(c[3:]) for c in commands if c[:2] == ["edge", "create"]],
            list(dict.fromkeys(connections)),
        )
        self.assertIn(["node", "execute", "demo", "start"], commands)
        self.assertEqual(output.getvalue().count('Leaf event from "finish"'), 2)
        self.assertIn(
            'Leaf event from "end": start middle end', output.getvalue()
        )

    async def test_example_rejects_cycles_before_connecting(self):
        with (
            patch.object(
                graph_example_strings_socket, "connections",
                (("A", "B"), ("B", "A")),
            ),
            patch.object(graph_example_strings_socket, "connect") as connect,
        ):
            with self.assertRaisesRegex(ValueError, "Cycle in example graph"):
                await graph_example_strings_socket.play()
            connect.assert_not_called()

    async def test_leaf_event_can_arrive_before_command_response(self):
        socket = Mock()
        socket.send = AsyncMock()
        responses = [
            {"uuid": "demo"},
            *([True] * 12),
            {"uuid": "demo", "ok": True},
            {
                "event": "leaf", "graph": "demo",
                "node": "F", "result": "A B C E F",
            },
            "A",
            {
                "event": "leaf", "graph": "demo",
                "node": "F", "result": "A B D E F",
            },
            {"uuid": "demo", "ok": True},
        ]
        socket.recv = AsyncMock(side_effect=[json.dumps(r) for r in responses])
        connection = AsyncMock()
        connection.__aenter__.return_value = socket
        output = StringIO()
        with (
            patch.object(
                graph_example_strings_socket, "connect",
                return_value=connection,
            ),
            redirect_stdout(output),
        ):
            await graph_example_strings_socket.play(graph_id="demo")
        self.assertIn('Leaf event from "F": A B C E F', output.getvalue())
        self.assertIn('Leaf event from "F": A B D E F', output.getvalue())

    async def test_example_reports_failed_graph_command(self):
        socket = Mock()
        socket.send = AsyncMock()
        socket.recv = AsyncMock(return_value=json.dumps({
            "ok": False, "reason": "missing graph",
        }))
        connection = AsyncMock()
        connection.__aenter__.return_value = socket
        with patch.object(
            graph_example_strings_socket, "connect", return_value=connection
        ):
            with self.assertRaisesRegex(RuntimeError, "missing graph"):
                await graph_example_strings_socket.play(graph_id="demo")
        socket.send.assert_awaited_once()

    async def test_example_runs_through_server_and_stops_graph(self):
        machine = Machine(tools, graph)
        with (
            patch.object(app, "m", machine),
            patch.object(app.log, "info") as info,
        ):
            server = asyncio.create_task(app.run(0))
            try:
                for _ in range(500):
                    if info.called:
                        break
                    await asyncio.sleep(0.01)
                self.assertTrue(info.called)
                port = info.call_args.args[1]
                project = os.path.dirname(os.path.dirname(__file__))
                script = os.path.join(
                    project, "play", "graph_example_strings_socket.py"
                )
                client = await asyncio.create_subprocess_exec(
                    sys.executable, "-I", script,
                    "--url", f"ws://127.0.0.1:{port}/socket",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                try:
                    stdout, stderr = await asyncio.wait_for(
                        client.communicate(), 10
                    )
                finally:
                    if client.returncode is None:
                        client.kill()
                        await client.wait()
                self.assertEqual(client.returncode, 0, stderr.decode())
                output = stdout.decode()
                self.assertIn('Leaf event from "F": A B C E F', output)
                self.assertIn('Leaf event from "F": A B D E F', output)
                graph_ids = await machine.graph_process.request("list")
                self.assertEqual(len(graph_ids), 1)
                result = await machine.graph_process.request(
                    "get", graph_ids[0]
                )
                self.assertFalse(result.running)
                self.assertCountEqual(result.nodes, "ABCDEF")
                self.assertEqual(
                    list(result.edges),
                    ["A_B", "B_C", "C_E", "B_D", "D_E", "E_F"],
                )
            finally:
                server.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await server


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

    async def test_execute_node_returns_string_as_json(self):
        await self.command.run("init", "demo")
        await self.command.run("node", "add", "demo", "a")
        await self.command.run("node", "add", "demo", "b")
        await self.command.run("edge", "create", "demo", "a", "b")
        await self.command.run("node", "execute", "demo", "a", text="hello")
        self.assertEqual(
            json.loads(self.socket.send.await_args.args[0]),
            "hello a",
        )
        await self.command.run("start", "demo")
        await self.command.run("stop", "demo")
        await self.command.run("get", "demo")
        snapshot = json.loads(self.socket.send.await_args.args[0])
        self.assertGreater(snapshot["ticks"], 0)

    async def test_removal_commands_update_graph_in_worker(self):
        await self.command.run("init", "demo")
        for node in ("a", "b", "c"):
            await self.command.run("node", "add", "demo", node)
        await self.command.run("edge", "create", "demo", "a", "b")
        await self.command.run("edge", "create", "demo", "b", "c")
        await self.command.run("node", "del", "demo", "b")
        self.assertTrue(json.loads(self.socket.send.await_args.args[0]))
        await self.command.run("get", "demo")
        snapshot = json.loads(self.socket.send.await_args.args[0])
        self.assertEqual(snapshot["nodes"], ["a", "c"])
        self.assertEqual(snapshot["edges"], [])
        await self.command.run("edge", "del", "demo", "a_b")
        self.assertTrue(json.loads(self.socket.send.await_args.args[0]))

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
