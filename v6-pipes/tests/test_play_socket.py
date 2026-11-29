import asyncio
import io
import os
import signal
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import AsyncMock, patch

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from websockets.sync.client import connect as sync_connect

import app
from machine import Machine
from machine.tools import Ping
from play import input_messages as play_socket_input_messages
from play import multi_message as play_socket_multi_message
from play import play_socket


class ClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_multiple_messages_wait_for_replies_on_one_connection(self):
        messages = []
        connections = []

        async def handler(socket):
            connections.append(socket)
            messages.append(await socket.recv())
            with self.assertRaises(asyncio.TimeoutError):
                await asyncio.wait_for(socket.recv(), 0.1)
            await socket.send("first reply")
            messages.append(await socket.recv())
            await socket.send("second reply")

        async with serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            output = io.StringIO()
            with patch.object(
                play_socket_multi_message, "connect",
                lambda _: connect(f"ws://127.0.0.1:{port}/socket"),
            ), redirect_stdout(output):
                await play_socket_multi_message.play(["twist", "hello"])

        self.assertEqual(len(connections), 1)
        self.assertEqual(messages, ["twist", "hello"])
        self.assertIn("Response: first reply", output.getvalue())
        self.assertIn("Response: second reply", output.getvalue())

    async def test_alt_mode_switches_callback_on_same_connection(self):
        machine = Machine()
        machine.message_alt_callback = AsyncMock()
        with patch.object(app, "m", machine):
            async with serve(
                app.handle_connection, "127.0.0.1", 0,
                process_request=app.process_request,
            ) as server:
                port = server.sockets[0].getsockname()[1]
                output = io.StringIO()
                with patch.object(
                    play_socket_multi_message, "connect",
                    lambda _: connect(f"ws://127.0.0.1:{port}/socket"),
                ), redirect_stdout(output):
                    await play_socket_multi_message.play(
                        ["/alt-mode", "hello"]
                    )

        machine.message_alt_callback.assert_awaited_once()
        self.assertEqual(
            machine.message_alt_callback.await_args.args[1], "hello"
        )
        self.assertIn("Response: /alt-mode", output.getvalue())
        self.assertIn("No response received", output.getvalue())

    async def test_interactive_client_sends_alt_mode_and_keyboard_messages(self):
        machine = Machine([Ping])
        with (
            patch.object(app, "m", machine),
            patch.object(
                machine, "message_alt_callback",
                wraps=machine.message_alt_callback,
            ) as callback,
        ):
            async with serve(
                app.handle_connection, "127.0.0.1", 0,
                process_request=app.process_request,
            ) as server:
                port = server.sockets[0].getsockname()[1]
                output = io.StringIO()
                with (
                    patch.object(
                        play_socket_input_messages, "connect",
                        lambda _: sync_connect(
                            f"ws://127.0.0.1:{port}/socket"
                        ),
                    ),
                    patch(
                        "builtins.input",
                        side_effect=["", "hello", '{"command":"ping"}', EOFError],
                    ),
                    redirect_stdout(output),
                ):
                    await asyncio.wait_for(
                        asyncio.to_thread(play_socket_input_messages.main), 5
                    )

        self.assertEqual(
            [call.args[1] for call in callback.await_args_list],
            ["hello", '{"command":"ping"}'],
        )
        self.assertIn("Response: /alt-mode", output.getvalue())
        self.assertIn("Empty message; not sent", output.getvalue())
        self.assertIn("No response received", output.getvalue())
        self.assertIn("Response: pong", output.getvalue())
        self.assertIn("Disconnected", output.getvalue())

    @unittest.skipUnless(os.name == "posix", "requires POSIX SIGINT")
    async def test_interactive_client_ctrl_c_closes_connection(self):
        disconnected = asyncio.Event()
        close_codes = []

        async def handler(socket):
            try:
                await socket.send(await socket.recv())
                await socket.wait_closed()
                close_codes.append(socket.close_code)
            finally:
                disconnected.set()

        async with serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            code = (
                "from play import input_messages as client\n"
                "from websockets.sync.client import connect\n"
                f"client.connect = lambda _: connect('ws://127.0.0.1:{port}')\n"
                "client.main()\n"
            )
            process = await asyncio.create_subprocess_exec(
                sys.executable, "-u", "-c", code,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                await asyncio.wait_for(
                    process.stdout.readuntil(b"Message: "), 5
                )
                process.send_signal(signal.SIGINT)
                await asyncio.wait_for(process.wait(), 5)
                _, stderr = await process.communicate()
                self.assertEqual(process.returncode, 0)
                self.assertNotIn(b"Traceback", stderr)
                await asyncio.wait_for(disconnected.wait(), 5)
                self.assertEqual(close_codes, [1000])
            finally:
                if process.returncode is None:
                    process.terminate()
                    await process.communicate()

    async def test_sends_message_and_prints_response(self):
        messages = []

        async def handler(socket):
            messages.append(await socket.recv())
            await socket.send("reply")

        async with serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            output = io.StringIO()
            with patch.object(
                play_socket, "connect",
                lambda _: connect(f"ws://127.0.0.1:{port}/socket"),
            ), redirect_stdout(output):
                await play_socket.play("hello")

        self.assertEqual(messages, ["hello"])
        self.assertIn("Response: reply", output.getvalue())

    async def test_reports_when_server_does_not_reply(self):
        machine = Machine()
        machine.echo_mode = False
        with patch.object(app, "m", machine):
            async with serve(
                app.handle_connection, "127.0.0.1", 0,
                process_request=app.process_request,
            ) as server:
                port = server.sockets[0].getsockname()[1]
                output = io.StringIO()
                with patch.object(
                    play_socket, "connect",
                    lambda _: connect(f"ws://127.0.0.1:{port}/socket"),
                ), redirect_stdout(output):
                    await asyncio.wait_for(play_socket.play("hello"), timeout=3)

        self.assertIn("Message hello", output.getvalue())
        self.assertIn("No response received", output.getvalue())
