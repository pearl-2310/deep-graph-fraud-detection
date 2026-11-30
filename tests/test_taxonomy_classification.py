
"""Tests for structural fraud-cluster classification."""

import networkx as nx
import pytest

from fraudgraph.reporting.taxonomy import classify


def make_graphs():
    """Create empty entity and transaction graphs."""
    return nx.Graph(), nx.DiGraph()


def add_account(graph, account_id):
    graph.add_node(account_id, kind="account")


def test_classifies_circular_ring():
    u, d = make_graphs()
    accounts = {"a1", "a2", "a3"}

    for account in accounts:
        add_account(u, account)

    d.add_edges_from([
        ("a1", "a2"),
        ("a2", "a3"),
        ("a3", "a1"),
    ])

    result, stats = classify(
        u, d, accounts,
        [{"nodes": ["a1", "a2", "a3"]}],
    )

    assert result == "CIRCULAR_RING"
    assert stats["cycle_coverage"] == 1.0
    assert stats["n_accounts"] == 3


def test_classifies_mule_hub_using_internal_degrees():
    u, d = make_graphs()

    members = {"hub"}
    for i in range(8):
        account = f"in_{i}"
        members.add(account)
        add_account(u, account)
        d.add_edge(account, "hub")

    for i in range(4):
        account = f"out_{i}"
        members.add(account)
        add_account(u, account)
        d.add_edge("hub", account)

    add_account(u, "hub")

    result, stats = classify(u, d, members, [])

    assert result == "MULE_HUB"
    assert stats["max_in_degree"] == 8
    assert stats["hub_account"] == "hub"


def test_classifies_synthetic_cluster_from_shared_device():
    u, d = make_graphs()

    members = {"device_1"}

    u.add_node("device_1", kind="device")

    for i in range(6):
        user = f"user_{i}"
        members.add(user)
        u.add_node(user, kind="user")
        u.add_edge(user, "device_1")

    result, stats = classify(u, d, members, [])

    assert result == "SYNTHETIC_CLUSTER"
    assert stats["n_users"] == 6
    assert stats["max_device_share"] == 6


def test_returns_unclassified_when_no_rule_matches():
    u, d = make_graphs()

    members = {"a1", "a2"}
    add_account(u, "a1")
    add_account(u, "a2")

    d.add_edge("a1", "a2")

    result, stats = classify(u, d, members, [])

    assert result == "UNCLASSIFIED"
    assert stats["cycle_coverage"] == 0.0


def test_cycle_coverage_counts_only_cluster_accounts():
    u, d = make_graphs()

    members = {"a1", "a2", "user_1"}
    add_account(u, "a1")
    add_account(u, "a2")
    u.add_node("user_1", kind="user")

    result, stats = classify(
        u,
        d,
        members,
        [{"nodes": ["a1", "a2", "user_1"]}],
    )

    assert result == "CIRCULAR_RING"
    assert stats["cycle_coverage"] == 1.0


def test_external_transactions_do_not_inflate_mule_hub_score():
    u, d = make_graphs()

    members = {"hub", "inside_1", "inside_2"}
    for account in members:
        add_account(u, account)

    # Only two incoming and one outgoing edges are inside the cluster.
    d.add_edges_from([
        ("inside_1", "hub"),
        ("inside_2", "hub"),
        ("hub", "inside_1"),
    ])

    # External accounts must not inflate the hub's internal degree.
    for i in range(10):
        external = f"external_{i}"
        d.add_edge(external, "hub")
        d.add_edge("hub", external)

    result, stats = classify(u, d, members, [])

    assert result == "UNCLASSIFIED"
    assert stats["max_in_degree"] == 2
    assert stats["hub_account"] is None


def test_external_users_do_not_inflate_device_sharing():
    u, d = make_graphs()

    members = {"device_1"}

    u.add_node("device_1", kind="device")

    for i in range(4):
        user = f"inside_{i}"
        members.add(user)
        u.add_node(user, kind="user")
        u.add_edge(user, "device_1")

    # Add users outside the cluster sharing the same device.
    for i in range(5):
        user = f"outside_{i}"
        u.add_node(user, kind="user")
        u.add_edge(user, "device_1")

    result, stats = classify(u, d, members, [])

    assert result == "UNCLASSIFIED"
    assert stats["max_device_share"] == 4


def test_rejects_directed_entity_graph():
    with pytest.raises(ValueError, match="undirected"):
        classify(nx.DiGraph(), nx.DiGraph(), {"a1"}, [])


def test_rejects_undirected_transaction_graph():
    with pytest.raises(ValueError, match="directed"):
        classify(nx.Graph(), nx.Graph(), {"a1"}, [])


def test_rejects_empty_cluster():
    with pytest.raises(ValueError, match="non-empty"):
        classify(nx.Graph(), nx.DiGraph(), set(), [])


def test_rejects_cluster_member_missing_from_entity_graph():
    with pytest.raises(ValueError, match="missing from the undirected graph"):
        classify(nx.Graph(), nx.DiGraph(), {"missing"}, [])


def test_rejects_cycle_without_nodes_collection():
    u, d = make_graphs()
    add_account(u, "a1")

    with pytest.raises(ValueError, match="nodes"):
        classify(u, d, {"a1"}, [{}])
