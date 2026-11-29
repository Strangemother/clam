"""In-memory graph collection and action dispatch."""

from .graph import Graph


class GraphBox:
    """Manages multiple graphs and dispatches actions.
    Called by `.process.run_graph_box()`
        
        box = GraphBox()
        while True:
            box.step_tick()
    """
    # stores all the graphs
    def __init__(self):
        self.graphs = {}

    def init(self, uuid=None, **kwargs):
        if uuid is not None:
            kwargs["uuid"] = uuid
        graph_uuid = kwargs.get("uuid")
        if graph_uuid in self.graphs:
            raise ValueError("Graph exists")
        g = Graph(**kwargs)
        self.graphs[g.uuid] = g
        return g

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
        """Step all the running graphs.
        Called by `.process.run_graph_box()`
        """
        messages = ()
        # print("Stepping ticks")
        for _ in range(steps):
            for graph_id, graph in self.graphs.items():
                if not graph.running:
                    continue
                _messages = graph.run_step_tick()
                messages += _messages
        return messages

    def node(self, action, gid, nid=None, **kwargs):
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
            return getattr(graph, fname)(nid, **kwargs)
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
    
    def edge(self, action, gid, *args, **kwargs):
        """Call upon a graph.run_X_edge method."""
        print('box:: edge', action, 'to', args)
        graph = self.get(gid)
        action = self.command_to_action(action)
        fname = f'run_{action}_edge'

        if graph is None:
            print('Missing graph', gid)
            return {"ok": False, "reason": f"missing graph {gid}"}

        if hasattr(graph, fname):
            return getattr(graph, fname)(*args, **kwargs)
        return {"ok": False, "reason": f"no method for action: {action}"}

    def connection_recv(self, action, *args, **kwargs):
        fmap = {
            "ready": None,
            # "init": self.init, #(*args)
            # "list": self.list, #()
            # "get": self.get, #(*args)
            # "delete": self.delete, #(*args)
        }

        if not (action in fmap):
            if hasattr(self, action):
                return getattr(self, action)(*args, **kwargs)
            raise ValueError(f"Unknown graph action: {action}")

        func = fmap.get(action)
        if func:
            return func(*args, **kwargs)