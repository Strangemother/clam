"""Send keyboard input and receive websocket messages concurrently."""

import asyncio

from prompt_toolkit import PromptSession
from prompt_toolkit.patch_stdout import patch_stdout
from websockets.asyncio.client import connect


async def receive(socket):
    async for message in socket:
        print("Response:", message)


async def send_input(socket, prompt="Message: "):
    session = PromptSession()
    while True:
        try:
            message = await session.prompt_async(prompt)
        except (KeyboardInterrupt, EOFError):
            return
        if not message.strip():
            print("Empty message; not sent")
            continue
        await socket.send(message)


async def interact(socket, prompt="Message: "):
    """Send keyboard messages and receive replies on an existing socket."""
    with patch_stdout():
        tasks = [
            asyncio.create_task(receive(socket)),
            asyncio.create_task(send_input(socket, prompt)),
        ]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for result in results:
                if isinstance(result, BaseException) and not isinstance(
                    result, asyncio.CancelledError
                ):
                    raise result


async def main():
    async with connect("ws://localhost:9091/socket") as socket:
        print("Connected")
        await socket.send("/alt-mode")
        await interact(socket)
        print("Disconnected")


if __name__ == "__main__":
    asyncio.run(main())
