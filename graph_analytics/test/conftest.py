import sys
from pathlib import Path

import networkx as nx
import pytest

ROOT = Path(__file__).resolve().parents[2]
MAIN_SRC = ROOT / "src"
ANALYTICS_PACKAGE = ROOT / "graph_analytics" / "src" / "fraudgraph"

sys.path.insert(0, str(MAIN_SRC))

import fraudgraph

if str(ANALYTICS_PACKAGE) not in fraudgraph.__path__:
    fraudgraph.__path__.append(str(ANALYTICS_PACKAGE))


@pytest.fixture(scope="session")
def graphs():
    graph = nx.MultiDiGraph()
    undirected = nx.Graph()
    transfer = nx.DiGraph()

    # Create 12 deterministic test nodes.
    for i in range(12):
        node = f"node_{i}"
        attributes = {"kind": "Customer" if i < 6 else "Account"}

        graph.add_node(node, **attributes)
        undirected.add_node(node, **attributes)
        transfer.add_node(node, **attributes)

    # Create three connected groups with weighted relationships.
    edges = [
        (0, 1), (1, 2), (2, 3), (3, 0),
        (4, 5), (5, 6), (6, 7), (7, 4),
        (8, 9), (9, 10), (10, 11), (11, 8),
        (3, 4), (7, 8),
    ]

    for source, target in edges:
        source_id = f"node_{source}"
        target_id = f"node_{target}"

        graph.add_edge(source_id, target_id, weight=1.0)
        undirected.add_edge(source_id, target_id, weight=1.0)
        transfer.add_edge(source_id, target_id, weight=1.0)

    return graph, undirected, transfer
