"""Build and run a branching string graph through the WebSocket server.

The first connection's source is the starting node. Use an acyclic graph.
"""

import argparse
import asyncio
import json
from uuid import uuid4

from websockets.asyncio.client import connect


connections = (
    ("A", "B"),
    ("B", "C"),
    ("C", "E"),
    ("B", "D"),
    ("D", "E"),
    ("E", "F"),
)

DEFAULT_URL = "ws://localhost:9091/socket"
RESPONSE_TIMEOUT = 5


def count_leaf_events(node, edges, path=frozenset()):
    if node in path:
        raise ValueError(f"Cycle in example graph at {node}")
    destinations = [end for start, end in edges if start == node]
    if not destinations:
        return 1
    return sum(
        count_leaf_events(end, edges, path | {node}) for end in destinations
    )


async def play(uri=DEFAULT_URL, graph_id=None):
    if not connections:
        raise ValueError("The example needs at least one connection")
    edges = tuple(dict.fromkeys(connections))
    nodes = dict.fromkeys(node for edge in edges for node in edge)
    start_node = edges[0][0]
    expected_leaves = count_leaf_events(start_node, edges)
    graph_id = graph_id or f"strings-{uuid4().hex}"
    leaves = []
    async with connect(uri) as socket:
        async def receive():
            try:
                message = await asyncio.wait_for(
                    socket.recv(), RESPONSE_TIMEOUT
                )
            except asyncio.TimeoutError as error:
                raise TimeoutError(
                    "Timed out waiting for graph messages"
                ) from error
            try:
                data = json.loads(message)
            except json.JSONDecodeError as error:
                raise RuntimeError(
                    f"Unexpected server response: {message}"
                ) from error

            if isinstance(data, dict) and data.get("event") == "leaf":
                if data.get("graph") == graph_id:
                    leaves.append((data["node"], data["result"]))
                    print(f'Leaf event from "{data["node"]}": {data["result"]}')
                return True, data
            if isinstance(data, dict) and set(data) == {"ticks"}:
                return True, data
            return False, data

        async def command(*args, **kwargs):
            payload = {"command": "graph", "args": args}
            if kwargs:
                payload["kwargs"] = kwargs
            message = json.dumps(payload)
            print("Sending:", message)
            await socket.send(message)
            while True:
                event, response = await receive()
                if not event:
                    break
            print("Response:", response)
            if (
                response is False
                or response is None
                or isinstance(response, dict) and response.get("ok") is False
            ):
                raise RuntimeError(f"Graph command failed: {response}")
            return response

        await command("init", graph_id, emit_leaf_events=True)
        for node in nodes:
            await command("node", "add", graph_id, node)
        for source, destination in edges:
            await command("edge", "create", graph_id, source, destination)
        await command("start", graph_id)
        try:
            await command("node", "execute", graph_id, start_node)
            while len(leaves) < expected_leaves:
                event, response = await receive()
                if not event:
                    raise RuntimeError(f"Unexpected graph response: {response}")
        finally:
            await command("stop", graph_id)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL)
    args = parser.parse_args()
    asyncio.run(play(args.url))


if __name__ == "__main__":
    main()
