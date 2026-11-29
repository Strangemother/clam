import asyncio
from io import StringIO
import unittest
from contextlib import nullcontext, redirect_stdout
from unittest.mock import AsyncMock, patch

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

import app
from machine import Machine
from machine.tools import graph
from machine.tools.graph import GraphProcess
from play import parallel as client
from play import graph_example_extra_params


class ParallelClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_extra_params_example_stays_open_unless_close_requested(self):
        socket = object()
        connection = AsyncMock()
        connection.__aenter__.return_value = socket
        connection.__aexit__.return_value = False

        with (
            patch.object(
                graph_example_extra_params, "connect", return_value=connection
            ),
            patch.object(
                graph_example_extra_params.parallel,
                "interact",
                new_callable=AsyncMock,
            ) as interact,
        ):
            await graph_example_extra_params.play(
                "ws://localhost/socket", sequence=()
            )
            interact.assert_awaited_once_with(
                socket, prompt="JSON command: "
            )

            interact.reset_mock()
            await graph_example_extra_params.play(
                "ws://localhost/socket", sequence=(), close=True
            )
            interact.assert_not_awaited()

    async def test_extra_params_sends_alt_mode_and_commands_as_raw_text(self):
        machine = Machine(graph)
        machine.broadcast_mode = False
        async with GraphProcess() as process:
            machine.graph_process = process
            with patch.object(app, "m", machine):
                async with serve(
                    app.handle_connection, "127.0.0.1", 0,
                    process_request=app.process_request,
                ) as server:
                    port = server.sockets[0].getsockname()[1]
                    output = StringIO()
                    with redirect_stdout(output):
                        await graph_example_extra_params.play(
                            f"ws://127.0.0.1:{port}/socket",
                            sequence=(
                                ("/alt-mode", 0),
                                ("/graph init g_0", 0),
                                ("/graph edge create g_0 a b", 0),
                            ),
                            close=True,
                        )

        transcript = output.getvalue()
        self.assertIn("Response: /alt-mode", transcript)
        self.assertIn(
            'Response: {"uuid": "g_0", "ticks": 0, "nodes": [], "edges": []}',
            transcript,
        )
        self.assertIn("Response: true", transcript)

    async def test_interact_uses_existing_socket_for_send_and_receive(self):
        received = []
        response_seen = asyncio.Event()

        class Session:
            def __init__(self):
                self.sent_message = False

            async def prompt_async(self, _prompt):
                if not self.sent_message:
                    self.sent_message = True
                    return '{"command":"ping"}'
                await response_seen.wait()
                raise EOFError

        async def handler(socket):
            received.append(await socket.recv())
            await socket.send("pong")
            await socket.wait_closed()

        def capture(*args):
            if args == ("Response:", "pong"):
                response_seen.set()

        async with serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            with (
                patch.object(client, "PromptSession", Session),
                patch.object(client, "patch_stdout", nullcontext),
                patch.object(client, "print", capture, create=True),
            ):
                async with connect(f"ws://127.0.0.1:{port}/socket") as socket:
                    await client.interact(socket, prompt="JSON command: ")

        self.assertEqual(received, ['{"command":"ping"}'])
        self.assertTrue(response_seen.is_set())

    async def test_receives_while_waiting_for_input(self):
        prompt_active = asyncio.Event()
        notice_seen = asyncio.Event()
        pong_seen = asyncio.Event()
        inputs = asyncio.Queue()
        received = []

        class Session:
            async def prompt_async(self, prompt):
                prompt_active.set()
                message = await inputs.get()
                if message is None:
                    raise EOFError
                return message

        async def handler(socket):
            received.append(await socket.recv())
            await prompt_active.wait()
            await socket.send("notice")
            received.append(await socket.recv())
            await socket.send("pong")
            await socket.wait_closed()

        def capture(*args):
            if args == ("Response:", "notice"):
                notice_seen.set()
            if args == ("Response:", "pong"):
                pong_seen.set()

        async with serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            with (
                patch.object(
                    client, "connect",
                    lambda _: connect(f"ws://127.0.0.1:{port}/socket"),
                ),
                patch.object(client, "PromptSession", Session),
                patch.object(client, "patch_stdout", nullcontext),
                patch.object(client, "print", capture, create=True),
            ):
                task = asyncio.create_task(client.main())
                try:
                    await asyncio.wait_for(notice_seen.wait(), 1)
                    self.assertFalse(task.done())
                    await inputs.put('{"command":"ping"}')
                    await asyncio.wait_for(pong_seen.wait(), 1)
                    await inputs.put(None)
                    await asyncio.wait_for(task, 1)
                finally:
                    if not task.done():
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)

        self.assertEqual(received, ["/alt-mode", '{"command":"ping"}'])

    async def test_server_disconnect_stops_waiting_for_input(self):
        prompt_active = asyncio.Event()

        class Session:
            async def prompt_async(self, prompt):
                prompt_active.set()
                await asyncio.Future()

        async def handler(socket):
            await socket.recv()
            await prompt_active.wait()

        async with serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            with (
                patch.object(
                    client, "connect",
                    lambda _: connect(f"ws://127.0.0.1:{port}/socket"),
                ),
                patch.object(client, "PromptSession", Session),
                patch.object(client, "patch_stdout", nullcontext),
            ):
                await asyncio.wait_for(client.main(), 1)
