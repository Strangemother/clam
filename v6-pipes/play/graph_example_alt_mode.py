"""
runs this:

    # Connected
    < /alt-mode
    > /graph ?
    delete, get, help, init, list, start, stop
    > /graph init g_0
    {"uuid": "g_0", "ticks": 0}
    > /graph start g_0
    {"uuid": "g_0", "ok": true}
    > /graph ?
    delete, get, help, init, list, start, stop
    > /graph list
    g_0
    > /graph get g_0
    {"uuid": "g_0", "ticks": 76976640}
    > /graph stop g_0
    {"uuid": "g_0", "ok": true}
    > /graph get g_0
    {"uuid": "g_0", "ticks": 109523200}
    > /graph get g_0
    {"uuid": "g_0", "ticks": 109523200}

"""

import argparse
import asyncio

from websockets.asyncio.client import connect


# The command to send,
# Timeout for each command, AFTER the previous command.
# e.g:
#  ("/graph get g_0", .5),
#  ("/graph stop g_0", 1.5), # runs 1.5 seconds after the previous response.
commands = (
    ("/graph ?", .5),
    ("/graph init g_0", .5),
    ("/graph start g_0", .5),
    ("/graph ?", .5),
    ("/graph list", .5),
    ("/graph get g_0", .5),
    ("/graph stop g_0", 10.5),
    ("/graph get g_0", .5),
    ("/graph get g_0", .5),
)


DEFAULT_URL = "ws://localhost:9091/socket"
RESPONSE_TIMEOUT = 1


async def send_and_receive(socket, message):
    print("Sending:", message)
    await socket.send(message)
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
        if not await send_and_receive(socket, "/alt-mode"):
            return
        for message, delay in sequence:
            await asyncio.sleep(delay)
            if not await send_and_receive(socket, message):
                break
        print("Disconnected")


def main():
    parser = argparse.ArgumentParser(description="Run the graph WebSocket example")
    parser.add_argument("--url", default=DEFAULT_URL)
    args = parser.parse_args()
    asyncio.run(play(args.url))


if __name__ == "__main__":
    main()