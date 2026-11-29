"""
Send extra params to a graph
"""

import argparse
import asyncio
import json

from websockets.asyncio.client import connect
import parallel


# The JSON command and delay after the previous response.
# Timeout for each command, AFTER the previous command.
# e.g:
#  ({"command": "graph", "args": ["get", "g_0"]}, .5),
commands = (
    # ({"command": "graph", "args": ["?"]}, .5),
    # ({"command": "graph", "args": ["init"], "kwargs": {"eggs": {"extra": 1}, "uuid": "g_0"}}, .3),
    # ({"command": "graph", "args": ["list"]}, .3),
    # ({"command": "graph", "args":["node", "add", "g_0", {"foo": 1}]}, .2),
    # ({"command": "graph", "args":["get", "g_0"]}, .2),
    # ({"command": "graph", "args": ["start", "g_0"]}, .5),
    ("/alt-mode", .2),
    ("/graph init g_0", .2),
    ("/graph node add g_0 a", .2),
    ("/graph node add g_0 b", .2),
    ("/graph edge create g_0 a b", .2),
)


DEFAULT_URL = "ws://localhost:9091/socket"
RESPONSE_TIMEOUT = 1


async def send_and_receive(socket, message):
    payload = message if isinstance(message, str) else json.dumps(message)
    print("Sending:", payload)
    await socket.send(payload)
    try:
        response = await asyncio.wait_for(
            socket.recv(), timeout=RESPONSE_TIMEOUT
        )
    except asyncio.TimeoutError:
        print("No response received")
        return False
    print("Response:", response)
    return True


async def play(uri=DEFAULT_URL, sequence=commands, close=False):
    async with connect(uri) as socket:
        print("Connected")
        for message, delay in sequence:
            await asyncio.sleep(delay)
            if not await send_and_receive(socket, message):
                break
        if not close:
            print("Enter JSON commands to keep using this connection.")
            await parallel.interact(socket, prompt="JSON command: ")
        print("Disconnected")


def main():
    parser = argparse.ArgumentParser(
        description="Run the graph JSON WebSocket example"
    )
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument(
        "--close",
        action="store_true",
        help="Close the socket after the scripted messages",
    )
    args = parser.parse_args()
    asyncio.run(play(args.url, close=args.close))


if __name__ == "__main__":
    main()