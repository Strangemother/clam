"""
App entry point for websocket server and website.
It's just a flask server or whatever, for:

+ Socket endpoint
+ A view for the nodes etc.

This is where the server starts and routes are defined.

    python app.py --port 9090
    # debug flask app

Then connect with websocket and interface:

    http://localhost:9091/
    ws://localhost:9091/socket

Currently the server uses websockets, not Flask. The default port is 9091;
when passing --port 9090, use port 9090 in the URLs as well.
"""

import argparse
import asyncio
import logging
from http import HTTPStatus

from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosedError

from machine import Machine
from machine import tools
from machine.tools import graph
from machine.tools.graph import GraphProcess

m = Machine(tools, graph)
log = logging.getLogger(__name__)


def process_request(connection, request):
    if request.path == "/":
        return connection.respond(HTTPStatus.OK, "Pipes websocket: /socket\n")
    if request.path != "/socket":
        return connection.respond(HTTPStatus.NOT_FOUND, "Not found\n")
    return None


async def handle_connection(socket):
    log.info("Connected %s", socket.request.path)
    m.on_connect(socket, socket.request.path)
    try:
        async for message in socket:
            await m.on_message(socket, message)
    except ConnectionClosedError as error:
        log.error("Connection error: %s", error)
    finally:
        m.on_disconnect(socket)
        log.info("Disconnected %s", socket.request.path)


async def run(port):
    async with GraphProcess() as graph_process:
        m.graph_process = graph_process
        event_handler = getattr(m, "broadcast_graph_messages", None)
        event_task = (
            asyncio.create_task(graph_process.forward_events(event_handler))
            if event_handler is not None
            else None
        )
        try:
            async with serve(
                handle_connection, "127.0.0.1", port,
                process_request=process_request,
            ) as server:
                port = server.sockets[0].getsockname()[1]
                log.info("Listening on ws://127.0.0.1:%s/socket", port)
                await graph_process.wait()
        finally:
            m.graph_process = None
            if event_task is not None:
                event_task.cancel()
                await asyncio.gather(event_task, return_exceptions=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pipes websocket server")
    parser.add_argument("--port", type=int, default=9091)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    logging.getLogger("websockets.server").setLevel(logging.WARNING)
    try:
        asyncio.run(run(args.port))
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError) as error:
        log.error("Server error: %s", error)
        raise SystemExit(1) from error

