"""Own the GraphBox in a process separate from the websocket server."""

import asyncio
import multiprocessing
import signal
from concurrent.futures import ThreadPoolExecutor

from .box import GraphBox


def run_graph_box(connection):
    """Runs within a spawned process, with a Pipe connection from
    the GraphProcess, receiving commands and sending back results.

    The pipe is receives commands from the parent in the form of
    a command:
    
            action, args, kwargs = connection.recv()
            sent to the 
            box.connection_recv(action, *args, **kwargs)`

    The result is send back through the pipe.
    """
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    box = GraphBox()
    try:
        while True:
            box.step_tick()
            if not connection.poll():
                continue

            action, args, kwargs = connection.recv()
            if action == "shutdown":
                connection.send((True, None))
                return
            try:
                result = box.connection_recv(action, *args, **kwargs)
                r = (True, result)
            except (TypeError, ValueError, KeyError) as error:
                r = (False, str(error))
            connection.send(r)
    finally:
        connection.close()


class GraphProcess:
    """Run graph commands sequentially in a server-owned child process.

        async with GraphProcess() as graph_process:
            async with serve(handle_websocket_connection, 
                "127.0.0.1", port, ...
            ) as server:
                await graph_process.wait()
                
    The "Machine" handles on_connect, on_message, and on_disconnect.
    """

    def __init__(self):
        context = multiprocessing.get_context("spawn")
        self.connection, self.child_connection = context.Pipe()
        self.process = context.Process(
            target=run_graph_box, args=(self.child_connection,)
        )
        self.executor = ThreadPoolExecutor(max_workers=1)

    async def __aenter__(self):
        try:
            self.process.start()
        except (OSError, RuntimeError):
            self.connection.close()
            self.child_connection.close()
            self.executor.shutdown(wait=True)
            self.process.close()
            raise
        self.child_connection.close()
        ready = False
        try:
            await asyncio.wait_for(self.request("ready"), 5)
            ready = True
        finally:
            if not ready:
                await self.close()
        return self

    async def __aexit__(self, _exc_type, _exc, _traceback):
        await self.close()

    def _request(self, action, args, kwargs):
        try:
            self.connection.send((action, args, kwargs))
            success, result = self.connection.recv()
        except (EOFError, OSError) as error:
            raise RuntimeError("Graph process disconnected") from error
        if not success:
            raise ValueError(result)
        return result

    async def request(self, action, *args, **kwargs):
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            self.executor, self._request, action, args, kwargs
        )

    async def wait(self):
        await asyncio.to_thread(self.process.join)
        raise RuntimeError(
            f"Graph process exited unexpectedly: {self.process.exitcode}"
        )

    async def close(self):
        error = None
        try:
            if self.process.is_alive():
                try:
                    await asyncio.wait_for(self.request("shutdown"), 3)
                except (asyncio.TimeoutError, RuntimeError, OSError) as exc:
                    error = exc
        finally:
            await asyncio.to_thread(self.process.join, 3)
            if self.process.is_alive():
                self.process.terminate()
                await asyncio.to_thread(self.process.join)
                if error is None:
                    error = RuntimeError("Graph process did not stop")
            self.connection.close()
            await asyncio.to_thread(self.executor.shutdown, wait=True)
            self.process.close()
        if error is not None:
            raise RuntimeError("Failed to stop graph process") from error