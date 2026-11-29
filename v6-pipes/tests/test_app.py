import asyncio
import unittest
from unittest.mock import AsyncMock, Mock, patch
from urllib.error import HTTPError
from urllib.request import urlopen

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosedOK, InvalidStatus

import app
from machine import Machine


class RecordingMachine:
    def __init__(self):
        self.events = []
        self.disconnected = asyncio.Event()

    def on_connect(self, socket, path):
        self.events.append(("connect", socket, path))

    async def on_message(self, socket, message):
        self.events.append(("message", socket, message))

    def on_disconnect(self, socket):
        self.events.append(("disconnect", socket))
        self.disconnected.set()


class ServerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.machine = RecordingMachine()
        self.machine_patch = patch.object(app, "m", self.machine)
        self.machine_patch.start()
        self.addCleanup(self.machine_patch.stop)
        self.server = await serve(
            app.handle_connection,
            "127.0.0.1",
            0,
            process_request=app.process_request,
        )
        self.port = self.server.sockets[0].getsockname()[1]

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()

    async def test_messages_and_disconnect_reach_machine(self):
        with self.assertLogs(app.log, level="INFO") as logs:
            async with connect(f"ws://127.0.0.1:{self.port}/socket") as socket:
                await socket.send('{"event":"foo"}')
                await socket.send(b"\x00\x01")
            await asyncio.wait_for(self.machine.disconnected.wait(), 1)
        self.assertEqual(
            logs.output,
            [
                "INFO:app:Connected /socket",
                "INFO:app:Disconnected /socket",
            ],
        )
        events = self.machine.events
        self.assertEqual(
            [event[0] for event in events],
            ["connect", "message", "message", "disconnect"],
        )
        self.assertEqual(events[0][2], "/socket")
        self.assertEqual(events[1][2], '{"event":"foo"}')
        self.assertEqual(events[2][2], b"\x00\x01")
        self.assertTrue(all(event[1] is events[0][1] for event in events))

    async def test_abrupt_disconnect_logs_error_and_notifies_machine(self):
        with self.assertLogs(app.log, level="ERROR") as logs:
            async with connect(f"ws://127.0.0.1:{self.port}/socket") as socket:
                socket.transport.abort()
                await asyncio.wait_for(self.machine.disconnected.wait(), 1)
        self.assertIn("Connection error:", logs.output[0])
        self.assertEqual(self.machine.events[-1][0], "disconnect")

    async def test_run_logs_bound_port(self):
        with patch.object(app.log, "info") as info:
            task = asyncio.create_task(app.run(0))
            try:
                for _ in range(100):
                    if info.called:
                        break
                    await asyncio.sleep(0.01)
                info.assert_called_once()
                message, port = info.call_args.args
                self.assertEqual(
                    message, "Listening on ws://127.0.0.1:%s/socket"
                )
                self.assertGreater(port, 0)
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

    async def test_unknown_websocket_path_is_rejected(self):
        with self.assertRaises(InvalidStatus):
            async with connect(f"ws://127.0.0.1:{self.port}/other"):
                pass
        self.assertEqual(self.machine.events, [])

    async def test_http_status_page(self):
        def request(path):
            try:
                with urlopen(f"http://127.0.0.1:{self.port}{path}") as response:
                    return response.status, response.read()
            except HTTPError as error:
                with error:
                    return error.code, error.read()

        status, body = await asyncio.to_thread(request, "/")
        self.assertEqual((status, body), (200, b"Pipes websocket: /socket\n"))
        status, _ = await asyncio.to_thread(request, "/other")
        self.assertEqual(status, 404)

    async def test_echo_mode_preserves_frames_and_only_replies_to_sender(self):
        machine = Machine()
        machine.broadcast_mode = False
        with patch.object(app, "m", machine):
            async with (
                connect(f"ws://127.0.0.1:{self.port}/socket") as sender,
                connect(f"ws://127.0.0.1:{self.port}/socket") as other,
            ):
                for message in ('{"event":"foo"}', b"\x00\x01"):
                    await sender.send(message)
                    self.assertEqual(
                        await asyncio.wait_for(sender.recv(), 1), message
                    )
                with self.assertRaises(asyncio.TimeoutError):
                    await asyncio.wait_for(other.recv(), 0.1)

                machine.echo_mode = False
                await sender.send("no echo")
                with self.assertRaises(asyncio.TimeoutError):
                    await asyncio.wait_for(sender.recv(), 0.1)

    async def test_broadcast_to_other_clients_and_disconnect(self):
        machine = Machine()
        with patch.object(app, "m", machine):
            async with (
                connect(f"ws://127.0.0.1:{self.port}/socket") as sender,
                connect(f"ws://127.0.0.1:{self.port}/socket") as first,
                connect(f"ws://127.0.0.1:{self.port}/socket") as second,
            ):
                for message in ("hello", b"\x00\x01"):
                    await sender.send(message)
                    for socket in (sender, first, second):
                        self.assertEqual(
                            await asyncio.wait_for(socket.recv(), 1), message
                        )
                with self.assertRaises(asyncio.TimeoutError):
                    await asyncio.wait_for(sender.recv(), 0.1)

                await first.close()
                for _ in range(100):
                    if len(machine.sockets) == 2:
                        break
                    await asyncio.sleep(0.01)
                self.assertEqual(len(machine.sockets), 2)

                machine.echo_mode = False
                await sender.send("broadcast only")
                self.assertEqual(
                    await asyncio.wait_for(second.recv(), 1), "broadcast only"
                )
                with self.assertRaises(asyncio.TimeoutError):
                    await asyncio.wait_for(sender.recv(), 0.1)

                machine.broadcast_mode = False
                await sender.send("not broadcast")
                with self.assertRaises(asyncio.TimeoutError):
                    await asyncio.wait_for(second.recv(), 0.1)

    async def test_broadcast_continues_when_peer_has_closed(self):
        machine = Machine()
        machine.echo_mode = False
        sender = Mock(spec=[])
        closed = Mock()
        closed.send = AsyncMock(side_effect=ConnectionClosedOK(None, None))
        other = Mock()
        other.send = AsyncMock()
        for socket in (sender, closed, other):
            machine.on_connect(socket, "/socket")

        with self.assertLogs("machine", level="WARNING") as logs:
            await machine.on_message(sender, "hello")
        other.send.assert_awaited_once_with("hello")
        self.assertIn("Broadcast failed:", logs.output[0])
