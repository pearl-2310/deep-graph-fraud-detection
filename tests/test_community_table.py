import math

import networkx as nx

from fraudgraph.analytics.communities import community_table


def test_fraud_rate_uses_account_labels_only():
    graph = nx.Graph()
    graph.add_node("U1", kind="user", is_fraud=1)
    graph.add_node("A1", kind="account", is_fraud=0)
    graph.add_node("A2", kind="account", is_fraud=1)

    result = community_table(
        graph,
        {"U1": 0, "A1": 0, "A2": 0},
    )

    assert result.iloc[0]["fraud_rate"] == 0.5


def test_fraud_rate_is_nan_when_community_has_no_accounts():
    graph = nx.Graph()
    graph.add_node("U1", kind="user", is_fraud=1)
    graph.add_node("D1", kind="device")

    result = community_table(
        graph,
        {"U1": 0, "D1": 0},
    )

    assert math.isnan(result.iloc[0]["fraud_rate"])


def test_fraud_rate_is_zero_when_no_account_is_fraudulent():
    graph = nx.Graph()
    graph.add_node("A1", kind="account", is_fraud=0)
    graph.add_node("A2", kind="account", is_fraud=0)

    result = community_table(
        graph,
        {"A1": 0, "A2": 0},
    )

    assert result.iloc[0]["fraud_rate"] == 0.0
