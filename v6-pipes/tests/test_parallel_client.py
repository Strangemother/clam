import asyncio
import unittest
from contextlib import nullcontext
from unittest.mock import patch

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

from play import play_socket_parallel as client


class ParallelClientTests(unittest.IsolatedAsyncioTestCase):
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
