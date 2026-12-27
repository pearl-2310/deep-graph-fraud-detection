import sys
from pathlib import Path
import pytest
from fraudgraph.data.generate import GenConfig, generate
from fraudgraph.graph.build import build_property_graph, transfer_digraph, undirected_simple


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


@pytest.fixture(scope="session")
def tables():
    return generate(GenConfig(n_users=300, n_legit_tx=1500, n_circular_rings=2, n_mule_hubs=2, n_synthetic_clusters=2))


@pytest.fixture(scope="session")
def graphs(tables):
    g = build_property_graph(tables)
    return g, undirected_simple(g), transfer_digraph(g)
