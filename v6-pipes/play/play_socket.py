"""
Play with the websocket socket

1. Connect to ws://localhost:9091/socket
2. Send a message and see the response

The server echoes messages when echo mode is enabled.
"""

import asyncio

from websockets.asyncio.client import connect


async def play(message):
    async with connect("ws://localhost:9091/socket") as socket:
        print("Connected")
        await socket.send(message)
        try:
            response = await asyncio.wait_for(socket.recv(), timeout=1)
            print("Response:", response)
        except asyncio.TimeoutError:
            print("No response received")


if __name__ == "__main__":
    asyncio.run(play('Hello'))