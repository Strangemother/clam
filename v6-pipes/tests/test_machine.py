import asyncio
import json
import unittest
from unittest.mock import AsyncMock, Mock, patch

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

import app
from machine import Machine
from machine.tools import Ping, Tool
from machine.tools import graph
from machine.tools.graph.graph import ArgsKwargs


class ParsingTests(unittest.TestCase):
    def setUp(self):
        self.machine = Machine()

    def test_text_and_binary_messages_are_converted(self):
        cases = [
            ('  {"command": "ping"}  ', {"command": "ping"}),
            (b'{"command": "ping"}', {"command": "ping"}),
            (" /example one two ", {
                "command": "example", "args": ["one", "two"],
            }),
            (b"/ping", {"command": "ping", "args": []}),
            ("  hello world  ", {"raw": "hello world"}),
            (b" hello ", {"raw": "hello"}),
        ]
        for message, expected in cases:
            with self.subTest(message=message):
                self.assertEqual(self.machine.message_to_json(message), expected)

    def test_invalid_json_is_reported(self):
        with self.assertRaises(json.JSONDecodeError):
            self.machine.message_to_json('{"command":')


class DispatchTests(unittest.IsolatedAsyncioTestCase):
    @unittest.expectedFailure
    async def test_empty_message_does_not_crash_alt_handler(self):
        socket = Mock()
        socket.send = AsyncMock()
        await Machine().message_alt_callback(socket, "")

    @unittest.expectedFailure
    async def test_invalid_json_does_not_crash_alt_handler(self):
        socket = Mock()
        socket.send = AsyncMock()
        await Machine().message_alt_callback(socket, "{invalid")

    async def test_loads_tool_lists_and_modules(self):
        machine = Machine([Ping], graph)
        self.assertIs(machine.tool_classes["ping"], Ping)
        self.assertIs(machine.tool_classes["graph"], graph.GraphCommand)

    async def test_json_command_dispatches_without_alt_mode(self):
        machine = Machine([Ping])
        machine.broadcast_mode = False
        socket = Mock()
        socket.send = AsyncMock()

        await machine.message_generic_callback(
            socket, '{"command":"ping","args":[]}'
        )
        socket.send.assert_awaited_once_with("pong")

        socket.send.reset_mock()
        await machine.message_generic_callback(socket, "hello")
        socket.send.assert_awaited_once_with("hello")

    async def test_registered_tool_receives_socket_content_and_arguments(self):
        calls = []

        class Capture(Tool):
            async def run(self, *args):
                calls.append((self.socket, self.content, args))

        machine = Machine()
        machine.onboard_tools([Capture])
        socket = Mock()
        content = {"command": "capture", "args": ["one", "two"]}
        self.assertTrue(await machine.digest_content(socket, content))
        self.assertEqual(calls, [(socket, content, ("one", "two"))])

        content = {"command": "capture"}
        self.assertTrue(await machine.digest_content(socket, content))
        self.assertEqual(calls[-1], (socket, content, ()))

    async def test_registered_tool_receives_keyword_arguments(self):
        calls = []

        class Capture(Tool):
            async def run(self, *args, **kwargs):
                calls.append((args, kwargs))

        machine = Machine([Capture])
        socket = Mock()
        content = {
            "command": "capture",
            "args": ["positional"],
            "kwargs": {"option": "value"},
        }
        self.assertTrue(await machine.digest_content(socket, content))
        self.assertEqual(calls, [(('positional',), {"option": "value"})])

    async def test_graph_messages_broadcast_text_and_json(self):
        machine = Machine()
        first = Mock()
        first.send = AsyncMock()
        second = Mock()
        second.send = AsyncMock()
        machine.sockets.update((first, second))

        await machine.broadcast_graph_messages(
            ("some message", {"ticks": 3000})
        )

        for socket in (first, second):
            self.assertEqual(
                [call.args[0] for call in socket.send.await_args_list],
                ["some message", '{"ticks": 3000}'],
            )

    async def test_graph_messages_serialize_node_results(self):
        machine = Machine()
        socket = Mock()
        socket.send = AsyncMock()
        machine.sockets.add(socket)
        await machine.broadcast_graph_messages(
            ({"event": "leaf", "result": ArgsKwargs(1, value="x")},)
        )
        self.assertEqual(
            json.loads(socket.send.await_args.args[0]),
            {
                "event": "leaf",
                "result": {"args": [1], "kwargs": {"value": "x"}},
            },
        )

    async def test_tool_errors_are_reported(self):
        class Failing(Tool):
            async def run(self, *args):
                raise ValueError("tool failed")

        machine = Machine([Failing])
        socket = Mock()
        socket.send = AsyncMock()
        await machine.digest_content(socket, {"command": "failing"})
        socket.send.assert_awaited_once_with("Error occurred:\n tool failed")

    async def test_unknown_command_and_content_do_not_run_a_tool(self):
        machine = Machine([Ping])
        socket = Mock()
        socket.send = AsyncMock()
        self.assertFalse(
            await machine.digest_content(socket, {"command": "unknown"})
        )
        self.assertFalse(await machine.digest_content(socket, {"other": 1}))
        socket.send.assert_awaited_once_with("No tool found\n")

    async def test_raw_content_is_routed_to_raw_handler(self):
        machine = Machine()
        socket = Mock()
        content = {"raw": "hello"}
        with patch.object(
            machine, "digest_command_raw", new_callable=AsyncMock
        ) as handler:
            await machine.digest_content(socket, content)
        handler.assert_awaited_once_with(socket, content)

    async def test_alt_mode_and_ping_are_scoped_to_each_socket(self):
        machine = Machine([Ping])
        machine.broadcast_mode = False
        with patch.object(app, "m", machine):
            async with serve(
                app.handle_connection, "127.0.0.1", 0,
                process_request=app.process_request,
            ) as server:
                port = server.sockets[0].getsockname()[1]
                url = f"ws://127.0.0.1:{port}/socket"
                async with connect(url) as first, connect(url) as second:
                    await first.send("/alt-mode")
                    self.assertEqual(
                        await asyncio.wait_for(first.recv(), 1), "/alt-mode"
                    )
                    await second.send("/ping")
                    self.assertEqual(
                        await asyncio.wait_for(second.recv(), 1), "/ping"
                    )
                    for message in ("/ping", '{"command":"ping"}', b"/ping"):
                        await first.send(message)
                        self.assertEqual(
                            await asyncio.wait_for(first.recv(), 1), "pong"
                        )
