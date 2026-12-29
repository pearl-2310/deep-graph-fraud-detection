import networkx as nx
import pytest
from fraudgraph.analytics import ranking


def test_pagerank_sums_to_one():
    g = nx.path_graph(5)
    nx.set_edge_attributes(g, 1, "weight")
    assert abs(sum(ranking.pagerank(g).values()) - 1) < 1e-6


def test_ppr_requires_a_known_seed():
    with pytest.raises(ValueError):
        ranking.personalized_pagerank(nx.path_graph(3), ["not-a-node"])
