"""Core graph model and JSON serialization."""

import json
from collections import defaultdict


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
        self.emit_leaf_events = kwargs.pop("emit_leaf_events", False)
        # Keyed by node id:  { 'a': node 'b': node}
        self.nodes = {}
        # Keyed list of edges:  { 'a_b': edge ...}
        self.edges = {}
        # Every node to nodes relationship:  { a: [b, c] ... }
        self.edge_graph = defaultdict(list)

        # Step data is an internal stash during iteration.
        # Stores results by node for the next step.
        self.step_data = defaultdict(list)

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

        """
        Here we'll pump the machine once, moving events 
        to their next node.

        The user has called a node, 
        node is executed and the result is stored
        next pump pushes the event down the edge to the next node
        node is executed and the result is stored
        next pump pushes the event down the edge to the next node
        repeat until all events are processed

        This means nodes naturally push events, event if they're
        called out of order. 
        For example to seed the graph, you call a node:

            graph.run_execute_node('a', 'hello')

        This executes the node function (wherever it is) and
        stashes the result into the step storage.
        Then the next pump moves it along.

            graph.run_step_tick() 
            # discovers any new events
            # grabs the destination nodes
            # calls the nodes with events
            # the nodes apply events
        
        This allows the graph to process events in steps.
        """
        # pick all events and move them
        if not self.step_data:
            return True
        pending, self.step_data = self.step_data, defaultdict(list)
        for nid, results in pending.items():
            for result in results:
                destinations = self.edge_graph.get(nid, ())
                if not destinations:
                    self.on_leaf_event(nid, result)
                    continue
                for destination in destinations:
                    if isinstance(result, ArgsKwargs):
                        self.run_execute_node(
                            destination, *result.args, **result.kwargs
                        )
                    else:
                        self.run_execute_node(destination, result)
        return True

    def run_execute_node(self, nid, *a, **kwargs):
        print("Execute node", nid)
        node = self.nodes.get(nid)
        if node is None:
            raise ValueError(f"Node does not exist: {nid}")
        result = node.execute(*a, **kwargs)
        # Store results 
        if result is None:
            # maybe log a warning for missing result
            # Don't store None results
            return None
        # Record for next step.
        self.step_data[nid].append(result)
        print("Stored result for", nid)
        # return for normal calls.
        return result
    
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
        a = kwargs['nid_a'] = kwargs.get("a", nid_a) or nid_a
        b = kwargs['nid_b'] = kwargs.get("b", nid_b) or nid_b
        name = f"{a}_{b}"
        kwargs['uuid'] = name
        print("Create edge", name)
        replacing = name in self.edges
        self.edges[name] = Edge(**kwargs)
        if replacing:
            self.edge_graph.clear()
            for edge in self.edges.values():
                self.edge_graph[edge.nid_a].append(edge.nid_b)
        else:
            self.edge_graph[a].append(b)
        return True

    def on_leaf_event(self, nid, result):
        """An event reached the end of a path, and has no destination.
        This _leaf_ node event has no next node and should be
        handled by the user or dropped."""
        # For now we can just print results.
        print(f'Leaf event from "{nid}":', result)
        if self.emit_leaf_events:
            self.send({
                "event": "leaf", "graph": self.uuid,
                "node": nid, "result": result,
            })

    # def run_add_edge(self, edge, **kwargs):
    #     kwargs = self.clean_data(edge, kwargs)
    #     print("Add edge", kwargs)
    #     edge = Edge(**kwargs)
    #     self.edges[edge.uuid] = edge
    #     return True

    def run_remove_node(self, node):
        print("Remove node", node)
        if node not in self.nodes:
            return True
        del self.nodes[node]
        self.step_data.pop(node, None)

        edges = []
        for key, edge in self.edges.items():
            node_in_edge = edge.nid_a == node or edge.nid_b == node
            if node_in_edge:
                edges.append(key)

        for edge in edges:
            self.run_remove_edge(edge)
        return True

    def run_remove_edge(self, edge):
        print("Remove edge", edge)
        removed = self.edges.pop(edge, None)
        if removed is None:
            return True
            
        destinations = self.edge_graph[removed.nid_a]
        destinations.remove(removed.nid_b)
        if not destinations:
            del self.edge_graph[removed.nid_a]
        return True


class Edge:
    uuid = None
    def __init__(self, *args, **kwargs):
        self.__dict__.update(kwargs)
        if self.uuid is None:
            self.uuid = f"e_{id(self)}"


class ArgsKwargs:
    """A simple container for args and kwargs 
    when sending events through the chain"""
    def __init__(self, *a, **kw):
        self.args = a
        self.kwargs = kw

    def to_dict(self):
        return {"args": self.args, "kwargs": self.kwargs}


class Node:
    uuid = None
    def __init__(self, *args, **kwargs):
        self.__dict__.update(kwargs)
        if self.uuid is None:
            self.uuid = f"n_{id(self)}"

    def execute(self, *a, **kw):
        """Run the node - whatever it does is 
        sent through the graph.

        For now, append the node ID to the first argument or text keyword.
        """
        print("Executing node", self.uuid)
        text = a[0] if a else kw.get("text", "")
        return f"{text} {self.uuid}".strip()
    # @property
    # def uuid(self):
    #     return self.get('uuid')


class GraphJSONEncoder(json.JSONEncoder):
    def default(self, obj):
        if hasattr(obj, "to_dict"):
            return obj.to_dict()
        return super().default(obj)