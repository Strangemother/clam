"""In-memory graph collection and action dispatch."""

from .graph import Graph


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

    def start(self, uuid):
        graph = self.get(uuid)
        if graph is None:
            raise ValueError(f"Graph does not exist: {uuid}")
        return graph.run_start_clock()

    def stop(self, uuid):
        graph = self.get(uuid)
        if graph is None:
            raise ValueError(f"Graph does not exist: {uuid}")
        return graph.run_stop_clock()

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

    def node(self, action, gid, nid=None):
        """Call upon a graph.run_X_node method
        return a dict result for socket response.
        """
        print('node', action, 'to', gid)
        graph = self.get(gid)
        action = self.command_to_action(action)
        fname = f'run_{action}_node'

        if graph is None:
            print('Missing graph', gid)
            return {"ok": False, 'reason': f'missing graph {gid}'}

        # call to graph.run_[add]_node
        if hasattr(graph, fname):
            return getattr(graph, fname)(nid)
        else:
            return {
                    "ok": False, 
                    "reason": f"no method for action: {action}"
                }

    def command_to_action(self, cmd):
        return {
                "del": "remove",
                "delete": "remove",
                "rm": "remove",
            }.get(cmd, cmd)
    
    def edge(self, action, gid, eid=None):
        """Call upon a graph.run_X_edge method."""
        print('edge', action, 'to', gid)
        graph = self.get(gid)
        action = self.command_to_action(action)
        fname = f'run_{action}_edge'

        if graph is None:
            print('Missing graph', gid)
            return {"ok": False, "reason": f"missing graph {gid}"}

        if hasattr(graph, fname):
            return getattr(graph, fname)(eid)
        return {"ok": False, "reason": f"no method for action: {action}"}

    def connection_recv(self, action, *args):
        fmap = {
            "ready": None,
            # "init": self.init, #(*args)
            # "list": self.list, #()
            # "get": self.get, #(*args)
            # "delete": self.delete, #(*args)
        }

        if not (action in fmap):
            if hasattr(self, action):
                return getattr(self, action)(*args)
            raise ValueError(f"Unknown graph action: {action}")

        func = fmap.get(action)
        if func:
            return func(*args)