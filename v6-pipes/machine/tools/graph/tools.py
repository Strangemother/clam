"""WebSocket commands for managing graphs."""

import json

from ..base import Tool
from .graph import GraphJSONEncoder


class GraphCommand(Tool):
    command = "graph"

    async def run(self, *args, **kwargs):
        """Call to graph tools:

            /graph init [id]
            /graph delete [id]
            /graph list
            /graph get [id]
            /graph start [id]
            /graph stop [id]

            /graph node add [gid] [nid]
            /graph node del [gid] [nid]
            
            /graph edge add [gid] [eid]
            /graph edge del [gid] [eid]
        """
        print("Graph tool", args)
        if len(args) == 0:
            print("No args")
            return
        cmd = args[0].strip().lower()
        cmd_map = {
            "?": "help"
        }
        cmd = cmd_map.get(cmd, cmd)
        name = f"run_{cmd}"
        method = getattr(self, name) if hasattr(self, name) else None
        if method:
            return await method(*args[1:], **kwargs)
        print("Unknown command", cmd)
        # return None

    async def run_help(self, *args):
        print("Help for graph")
        cmds = self.get_run_commands()
        await self.send_list_type(cmds)

    def get_run_commands(self):
        cmds = []
        n = "run_"
        for x in dir(self):
            if not x.startswith(n):
                continue
            cmds.append(x[len(n):])
        return cmds

    async def send_list_type(self, data):
        await self.socket.send(", ".join(data))

    async def send_dict_type(self, data):
        sd = json.dumps(data, cls=GraphJSONEncoder)
        await self.socket.send(sd)

    async def graph_request(self, action, *args, **kwargs):
        if self.machine.graph_process is None:
            raise RuntimeError("Graph process is not running")
        return await self.machine.graph_process.request(action, *args, **kwargs)

    async def run_init(self, *args, **kwargs):
        print("graph-tool::run_init", args, kwargs)
        graph = await self.graph_request("init", *args, **kwargs)
        await self.send_dict_type(graph)

    async def run_list(self, *args):
        print("List graphs")
        # return "graph list"
        await self.send_list_type(await self.graph_request("list"))

    async def run_node(self, *args, **kwargs):
        res = await self.graph_request("node", *args, **kwargs)
        await self.send_dict_type(res)

    async def run_edge(self, *args, **kwargs):
        res = await self.graph_request("edge", *args, **kwargs)
        await self.send_dict_type(res)

    async def run_get(self, uuid, *args):
        print("Get graph", args)
        # return "graph details"
        graph = await self.graph_request("get", uuid)
        await self.send_dict_type(graph)

    async def run_start(self, uuid, *args):
        started = await self.graph_request("start", uuid)
        await self.send_dict_type({"uuid": uuid, "ok": started})

    async def run_stop(self, uuid, *args):
        stopped = await self.graph_request("stop", uuid)
        await self.send_dict_type({"uuid": uuid, "ok": stopped})

    async def run_delete(self, uuid, *args):
        print("Delete graph", uuid)
        deleted = await self.graph_request("delete", uuid)
        await self.send_dict_type({"uuid": uuid, "ok": deleted})