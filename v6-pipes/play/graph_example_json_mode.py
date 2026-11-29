"""
runs this:

    # Connected
    > {"command": "graph", "args": ["?"]}
    delete, edge, get, help, init, list, node, start, stop
    > {"command": "graph", "args": ["init"], "kwargs": {"uuid": "g_0"}}
    {"uuid": "g_0", "ticks": 0}
    > {"command": "graph", "args": ["start", "g_0"]}
    {"uuid": "g_0", "ok": true}
    > {"command": "graph", "args": ["node", "add", "g_0", "n_0"]}
    true
    > {"command": "graph", "args": ["edge", "add", "g_0", "e_0"]}
    true
    > {"command": "graph", "args": ["list"]}
    g_0
    > {"command": "graph", "args": ["get", "g_0"]}
    {"uuid": "g_0", "ticks": 76976640}
    > {"command": "graph", "args": ["stop", "g_0"]}
    {"uuid": "g_0", "ok": true}
    > {"command": "graph", "args": ["get", "g_0"]}
    {"uuid": "g_0", "ticks": 109523200}
    > {"command": "graph", "args": ["get", "g_0"]}
    {"uuid": "g_0", "ticks": 109523200}

"""

import argparse
import asyncio
import json

from websockets.asyncio.client import connect


# The JSON command and delay after the previous response.
# Timeout for each command, AFTER the previous command.
# e.g:
#  ({"command": "graph", "args": ["get", "g_0"]}, .5),
commands = (
    ({"command": "graph", "args": ["?"]}, .5),
    ({"command": "graph", "args": ["init"], "kwargs": {"uuid": "g_0"}}, .5),
    ({"command": "graph", "args": ["start", "g_0"]}, .5),
    ({"command": "graph", "args": ["node", "add", "g_0", "n_0"]}, .5),
    ({"command": "graph", "args": ["node", "del", "g_0", "n_0"]}, .5),
    ({"command": "graph", "args": ["edge", "add", "g_0", "e_0"]}, .5),
    ({"command": "graph", "args": ["edge", "del", "g_0", "e_0"]}, .5),
    ({"command": "graph", "args": ["list"]}, .5),
    ({"command": "graph", "args": ["get", "g_0"]}, .5),
    ({"command": "graph", "args": ["stop", "g_0"]}, 5.5),
    ({"command": "graph", "args": ["get", "g_0"]}, .5),
    ({"command": "graph", "args": ["get", "g_0"]}, .5),
)


DEFAULT_URL = "ws://localhost:9091/socket"
RESPONSE_TIMEOUT = 1


async def send_and_receive(socket, message):
    payload = json.dumps(message)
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


async def play(uri=DEFAULT_URL, sequence=commands):
    async with connect(uri) as socket:
        print("Connected")
        for message, delay in sequence:
            await asyncio.sleep(delay)
            if not await send_and_receive(socket, message):
                break
        print("Disconnected")


def main():
    parser = argparse.ArgumentParser(
        description="Run the graph JSON WebSocket example"
    )
    parser.add_argument("--url", default=DEFAULT_URL)
    args = parser.parse_args()
    asyncio.run(play(args.url))


if __name__ == "__main__":
    main()