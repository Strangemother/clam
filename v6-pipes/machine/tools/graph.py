"""
The reason why this library exists is to handle graph tools.

1. create and manage graphs.

- create new (forever)
- get graph
"""

from .base import Tool
import json


class Graph:
    """The Graph object maintains graph info - an easy way to track all the parts of a graph"""
    def __init__(self, uuid):
        self.ticks = 0
        self.uuid = uuid 
        self.running = True

    def to_dict(self):
        """Used as JSON response."""
        return {"uuid": self.uuid, "ticks": self.ticks}
    
    def __repr__(self):
        return f'Graph(uuid="{self.uuid}")'
    
    def __str__(self):
        return f"Graph({self.uuid})"

    def run_start_clock(self):
        """Run the graph forever"""
        print("Start clock")
        self.running = True
        return True

    def run_stop_clock(self):
        """Stop the running graph"""
        print("Stop clock")
        self.running = False
        return True

    def run_step_tick(self, ticks=1):
        """Run one step of graph work and steps. tick 1 by default."""
        self.ticks += ticks
        return True
    
    def run_add_node(self, node):
        print("Add node", node)
        return True

    def run_add_edge(self, edge):
        print("Add edge", edge)
        return True

    def run_remove_node(self, node):
        print("Remove node", node)
        return True

    def run_remove_edge(self, edge):
        print("Remove edge", edge)
        return True

    
    

class GraphJSONEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Graph):
            return obj.to_dict()
        return super().default(obj)


class GraphBox:
    # stores all the graphs 
    def __init__(self):
        self.graphs = {}

    def init(self, uuid=None):
        if uuid in self.graphs:
            raise ValueError("Graph exists")
        if uuid is None:
            uuid = f"g_{len(self.graphs)}"
        self.graphs[uuid] = Graph(uuid=uuid)
        return self.graphs[uuid]

    def list(self):
        return list(self.graphs.keys())

    def get(self, uuid):
        return self.graphs.get(uuid)

    def delete(self, uuid):
        self.graphs.pop(uuid, None)
        return not (uuid in self.graphs)

    def step_tick(self, steps=256):
        # print("Stepping ticks")
        for _ in range(steps):
            for graph_id, graph in self.graphs.items():
                if not graph.running:
                    continue
                graph.run_step_tick()
                
    def connection_recv(self, action, *args):

        fmap = {
            "ready": None, 
            "init": self.init, #(*args)
            "list": self.list, #()
            "get": self.get, #(*args)
            "delete": self.delete, #(*args)
        }

        if not (action in fmap): 
            raise ValueError(f"Unknown graph action: {action}")
        
        func = fmap.get(action)
        if func:
            return func(*args)
        
        # if action == "ready":
        #     result = None
        # elif action == "init":
        #     result = self.init(*args)#.to_dict()
        # elif action == "list":
        #     result = self.list()
        # elif action == "get":
        #     graph = self.get(*args)
        #     result = None 
        #     if graph:
        #         result = graph#.to_dict()
        # elif action == "delete":
        #     result = self.delete(*args)
        # else:
        #     raise ValueError(f"Unknown graph action: {action}")
        # return result
    
        
class GraphCommand(Tool):
    command = "graph"

    async def run(self, *args):
        """Call to graph tools:

            /graph init [id]
            /graph list
            /graph get [id]
            /graph delete [id]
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
            return await method(*args[1:])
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

    async def graph_request(self, action, *args):
        if self.machine.graph_process is None:
            raise RuntimeError("Graph process is not running")
        return await self.machine.graph_process.request(action, *args)

    async def run_init(self, uuid=None, *args):
        print("Init graph", uuid)
        g = await self.graph_request("init", uuid)
        await self.send_dict_type(g)

    async def run_list(self, *args):
        print("List graphs")
        # return "graph list"
        await self.send_list_type(await self.graph_request("list"))

    async def run_get(self, uuid, *args):
        print("Get graph", args)
        # return "graph details"
        graph = await self.graph_request("get", uuid)
        await self.send_dict_type(graph)

    async def run_delete(self, uuid, *args):
        print("Delete graph", uuid)
        deleted = await self.graph_request("delete", uuid)
        await self.send_dict_type({"uuid": uuid, "ok": deleted})
