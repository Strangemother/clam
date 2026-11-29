"""Run a branching graph locally: A -> B -> C and A -> B -> D.

$ python play/graph_example_strings.py 
    Add node {'uuid': 'A'}
    Add node {'uuid': 'B'}
    Add node {'uuid': 'C'}
    Add node {'uuid': 'D'}
    Create edge A_B
    Create edge B_C
    Create edge B_D
    Execute node A
    Executing node A
    Stored result for A
    Execute node B
    Executing node B
    Stored result for B
    Execute node C
    Executing node C
    Stored result for C
    Execute node D
    Executing node D
    Stored result for D
    
    Leaf event from "C": A B C
    Leaf event from "D": A B D
"""

import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from machine.tools.graph.graph import Graph


def main():
    graph = Graph()
    for name in "ABCD":
        graph.run_add_node(name)
    for source, destination in (("A", "B"), ("B", "C"), ("B", "D")):
        graph.run_create_edge(source, destination)

    graph.run_execute_node("A")
    while graph.step_data:
        graph.run_step_tick()


if __name__ == "__main__":
    main()
