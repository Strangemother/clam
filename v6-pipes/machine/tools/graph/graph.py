"""Core graph model and JSON serialization."""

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