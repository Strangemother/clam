"""
Play with the websocket socket

1. Connect to ws://localhost:9091/socket
2. Send a message and see the response

The server echoes messages when echo mode is enabled.
Messages use one connection and each waits briefly for a response.
"""

import asyncio

from websockets.asyncio.client import connect


async def play(messages):
    async with connect("ws://localhost:9091/socket") as socket:
        print("Connected")
        for message in messages:
            print("Sending:", message)
            await socket.send(message)
            try:
                response = await asyncio.wait_for(socket.recv(), timeout=1)
                print("Response:", response)
            except asyncio.TimeoutError:
                print("No response received")


if __name__ == "__main__":
    messages = ['/alt-mode', 'hello', '{ "command": "ping" }']
    asyncio.run(play(messages))