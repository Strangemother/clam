"""Core graph model and JSON serialization."""

import json


class Graph:
    """The Graph object maintains graph info -
    an easy way to track all the parts of a graph"""

    def __init__(self, **kwargs):
        self.ticks = 0
        self.messages = ()
        uuid = kwargs.get('uuid')
        if uuid is None:
            uuid = f"g_{id(self)}"
        self.uuid = uuid

        self.running = kwargs.pop('start', False)
        self.nodes = {}
        self.edges = {}

        self.__dict__.update(kwargs)

    def to_dict(self):
        """Used as JSON response."""
        return {
            "uuid": self.uuid, 
            "ticks": self.ticks,
            "nodes": list(self.nodes.keys()),
            "edges": list(self.edges.keys()),
        }

    def __repr__(self):
        return f'Graph(uuid="{self.uuid}")'

    def __str__(self):
        return f"Graph({self.uuid})"

    def send(self, data):
        """Queue a message for delivery by the graph process."""
        print("Send", data)
        self.messages += (data,)

    def drain_messages(self):
        msgs = self.messages
        self.messages = ()
        return msgs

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
        self.perform_step()
        return self.drain_messages()
    
    def perform_step(self):
        """Run a step of the graph, calling nodes with 
        flowing events. """
        if self.ticks % 10_000_000 == 0:
            print(f"Step {self.ticks:,}")
            self.send({"ticks": self.ticks})
        return True
    
    def clean_data(self, a, k):
        if type(a) is dict:
            k.update(a)
        elif type(a) is str:
            k['uuid'] = a
        return k
    
    def run_add_node(self, node:(str, dict), **kwargs):
        """Add a node, passing a dict definition"""
        kwargs = self.clean_data(node, kwargs)
        print("Add node", kwargs)
        node = Node(**kwargs)
        self.nodes[node.uuid] = node
        return True

    def run_create_edge(self, nid_a=None, nid_b=None, **kwargs):
        """Simplified edge creation."""
        kwargs['nid_a'] = kwargs.get("a", nid_a) or nid_a
        kwargs['nid_b'] = kwargs.get("b", nid_b) or nid_b
        name = f"{nid_a}_{nid_b}"
        kwargs['uuid'] = name
        print("Create edge", name)
        self.edges[name] = Edge(**kwargs)
        return True

    # def run_add_edge(self, edge, **kwargs):
    #     kwargs = self.clean_data(edge, kwargs)
    #     print("Add edge", kwargs)
    #     edge = Edge(**kwargs)
    #     self.edges[edge.uuid] = edge
    #     return True

    def run_remove_node(self, node):
        print("Remove node", node)
        return True

    def run_remove_edge(self, edge):
        print("Remove edge", edge)
        return True


class Edge:
    uuid = None
    def __init__(self, *args, **kwargs):
        self.__dict__.update(kwargs)
        if self.uuid is None:
            self.uuid = f"e_{id(self)}"


class Node:
    uuid = None
    def __init__(self, *args, **kwargs):
        self.__dict__.update(kwargs)
        if self.uuid is None:
            self.uuid = f"n_{id(self)}"

    # @property
    # def uuid(self):
    #     return self.get('uuid')


class GraphJSONEncoder(json.JSONEncoder):
    def default(self, obj):
        if hasattr(obj, "to_dict"):
            return obj.to_dict()
        return super().default(obj)