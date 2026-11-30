import asyncio
import os
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch

from websockets.asyncio.server import serve

import app
from machine import Machine, tools
from machine.tools import graph
from machine.tools.graph import GraphProcess
from ui.app import app as ui_app


class UITests(unittest.TestCase):
    def test_page_and_static_assets_are_served(self):
        client = ui_app.test_client()
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"WebSocket console", response.data)
        self.assertIn(b"/static/ui.css", response.data)
        self.assertIn(b"/static/ui.js", response.data)
        self.assertIn(b"List graphs", response.data)
        self.assertIn(b"Delete graph", response.data)
        self.assertIn(b"Delete node", response.data)
        self.assertIn(b"Send command", response.data)
        self.assertIn(b'v-for="event in newestEvents"', response.data)
        for label in (
            b"Graph help", b"Get graph", b"Start graph", b"Stop graph",
            b"Add edge", b"Delete edge",
        ):
            self.assertIn(label, response.data)
        for asset in ("ui.css", "ui.js"):
            response = client.get(f"/static/{asset}")
            self.assertEqual(response.status_code, 200)
            response.close()

    def test_edge_actions_share_node_fields(self):
        response = ui_app.test_client().get("/")
        page = response.get_data(as_text=True)
        edge_form = page.split('@submit.prevent="createEdge"', 1)[1]
        edge_form = edge_form.split("</form>", 1)[0]
        self.assertIn('id="edge-source"', edge_form)
        self.assertIn('id="edge-destination"', edge_form)
        self.assertNotIn('id="edge-id"', edge_form)
        self.assertIn('type="button" class="secondary" @click="deleteEdge"',
                      edge_form)
        delete_button = edge_form.split('@click="deleteEdge"', 1)[1]
        delete_button = delete_button.split(">", 1)[0]
        self.assertIn("!edgeSource.trim()", delete_button)
        self.assertIn("!edgeDestination.trim()", delete_button)
        self.assertIn("Add edge", edge_form)
        self.assertIn("Delete edge", edge_form)


@unittest.skipUnless(shutil.which("node"), "Node.js is required")
class UIWebSocketTests(unittest.IsolatedAsyncioTestCase):
    async def test_console_sends_and_receives_through_websocket(self):
        machine = Machine(tools, graph)
        async with GraphProcess() as worker:
            machine.graph_process = worker
            await self.run_console(machine)

    async def run_console(self, machine):
        with patch.object(app, "m", machine):
            async with serve(
                app.handle_connection, "127.0.0.1", 0,
                process_request=app.process_request,
            ) as server:
                port = server.sockets[0].getsockname()[1]
                env = os.environ.copy()
                env["UI_TEST_WS_URL"] = f"ws://127.0.0.1:{port}/socket"
                script = Path(__file__).with_suffix(".js")
                process = await asyncio.create_subprocess_exec(
                    "node", "--test", str(script), env=env,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                try:
                    output, errors = await asyncio.wait_for(
                        process.communicate(), 10
                    )
                finally:
                    if process.returncode is None:
                        process.kill()
                        await process.wait()
                self.assertEqual(
                    process.returncode, 0,
                    (output + errors).decode(errors="replace"),
                )
