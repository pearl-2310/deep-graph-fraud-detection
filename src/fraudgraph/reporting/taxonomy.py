
"""Fraud typologies, graph artifact loading, and cluster classification."""

from __future__ import annotations

import pickle
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import networkx as nx


TYPES = {
    "CIRCULAR_RING": (
        "Circular laundering ring",
        "A loop of accounts that pass funds around in time order with little value lost per hop "
        "(layering / round-tripping). Sparse internal transfers (~1 per account), high cycle coverage, "
        "round-trip max-flow close to 100% of outflow, often shared device/IP across owners.",
    ),
    "MULE_HUB": (
        "Hub-and-spoke mule network",
        "One collection account receives many small payments from outside accounts (victims), fans the money "
        "out to a set of mule accounts, which forward them to a collector. Signature: extreme in-degree at the hub, "
        "fan-out then fan-in, partial shared infrastructure.",
    ),
    "SYNTHETIC_CLUSTER": (
        "Synthetic-identity cluster",
        "Many 'users' sharing one device and IP, with dense mutual transfers that fabricate transaction history "
        "(bust-out preparation). Signature: high device/IP sharing, dense internal transfers (>2.5 per account).",
    ),
    "UNCLASSIFIED": (
        "Unclassified suspicious cluster",
        "Flagged by the model but matches no known signature - triage manually.",
    ),
}


def _load_graph(artifacts_dir: Path) -> tuple[nx.Graph, nx.Graph]:
    """Load and validate the undirected and transaction graphs.

    Only load graph artifacts from trusted sources because pickle files
    can execute arbitrary code during deserialization.
    """
    artifacts_dir = Path(artifacts_dir)

    if not artifacts_dir.is_dir():
        raise FileNotFoundError(
            f"Artifact directory does not exist: {artifacts_dir}"
        )

    graph_path = artifacts_dir / "graph.pkl"

    if not graph_path.is_file():
        raise FileNotFoundError(
            f"Graph artifact does not exist: {graph_path}"
        )

    try:
        with graph_path.open("rb") as file:
            graph_data = pickle.load(file)
    except (OSError, pickle.UnpicklingError, EOFError) as exc:
        raise ValueError(
            f"Unable to load graph artifact: {graph_path}"
        ) from exc

    if not isinstance(graph_data, Mapping):
        raise ValueError("Graph artifact must contain a mapping.")

    if "undirected" not in graph_data or "transfers" not in graph_data:
        raise ValueError(
            "Graph artifact must contain 'undirected' and 'transfers'."
        )

    undirected = graph_data["undirected"]
    transfers = graph_data["transfers"]

    if not isinstance(undirected, nx.Graph) or undirected.is_directed():
        raise ValueError(
            "'undirected' must be an undirected NetworkX graph."
        )

    if not isinstance(transfers, nx.Graph):
        raise ValueError(
            "'transfers' must be a NetworkX graph."
        )

    return undirected, transfers


def classify(
    u: nx.Graph,
    d: nx.DiGraph,
    members: set[str],
    cycles: list[dict[str, Any]],
) -> tuple[str, dict[str, Any]]:
    """Classify a suspicious cluster using its internal graph structure.

    The thresholds are heuristic rules supplied by the project handoff.
    They should be validated against representative labelled data before
    being treated as production fraud-detection thresholds.
    """
    if not isinstance(u, nx.Graph) or u.is_directed():
        raise ValueError("u must be an undirected NetworkX graph.")

    if not isinstance(d, nx.DiGraph):
        raise ValueError("d must be a directed NetworkX graph.")

    if not isinstance(members, set) or not members:
        raise ValueError("members must be a non-empty set of node IDs.")

    if not all(isinstance(node, str) and node.strip() for node in members):
        raise ValueError("members must contain non-empty string node IDs.")

    if not isinstance(cycles, list):
        raise ValueError("cycles must be a list of cycle dictionaries.")

    missing_nodes = members.difference(u.nodes)
    if missing_nodes:
        raise ValueError(
            "Cluster members are missing from the undirected graph: "
            f"{sorted(missing_nodes)}"
        )

    missing_kinds = [
        node for node in members
        if not isinstance(u.nodes[node].get("kind"), str)
        or not u.nodes[node]["kind"].strip()
    ]
    if missing_kinds:
        raise ValueError(
            "Cluster members have missing or invalid kind attributes: "
            f"{sorted(missing_kinds)}"
        )

    accounts = {
        node for node in members
        if u.nodes[node]["kind"] == "account"
    }
    users = {
        node for node in members
        if u.nodes[node]["kind"] == "user"
    }

    # Restrict transaction calculations to the suspicious cluster.
    internal = d.subgraph(accounts)
    account_count = len(accounts)
    internal_transfers_per_account = (
        internal.number_of_edges() / account_count if account_count else 0.0
    )

    # Count only account nodes from detected cycles that belong to this cluster.
    cycle_accounts: set[str] = set()

    for index, cycle in enumerate(cycles):
        if not isinstance(cycle, dict):
            raise ValueError(f"Cycle at index {index} must be a dictionary.")

        cycle_nodes = cycle.get("nodes")
        if not isinstance(cycle_nodes, (list, tuple, set)):
            raise ValueError(
                f"Cycle at index {index} must contain a 'nodes' collection."
            )

        for node in cycle_nodes:
            if node in accounts:
                cycle_accounts.add(node)

    cycle_coverage = (
        len(cycle_accounts) / account_count if account_count else 0.0
    )

    # Convert the degree view into numeric values before selecting the hub.
    internal_in_degrees = dict(internal.in_degree())
    internal_out_degrees = dict(internal.out_degree())

    hub_account = None
    max_in_degree = 0
    hub_out_degree = 0

    if accounts:
        hub_account = max(
            accounts,
            key=lambda node: internal_in_degrees.get(node, 0),
        )
        max_in_degree = internal_in_degrees.get(hub_account, 0)
        hub_out_degree = internal_out_degrees.get(hub_account, 0)

    # Count device connections only to users inside this cluster.
    device_user_counts: dict[str, int] = {}

    for user in users:
        for neighbor in u.neighbors(user):
            if (
                neighbor in members
                and u.nodes[neighbor].get("kind") == "device"
            ):
                device_user_counts[neighbor] = (
                    device_user_counts.get(neighbor, 0) + 1
                )

    max_device_share = max(device_user_counts.values(), default=0)

    stats: dict[str, Any] = {
        "n_users": len(users),
        "n_accounts": account_count,
        "internal_transfers_per_account": round(
            internal_transfers_per_account, 2
        ),
        "cycle_coverage": round(cycle_coverage, 2),
        "max_in_degree": max_in_degree,
        "max_device_share": max_device_share,
        "hub_account": (
            hub_account if max_in_degree >= 8 else None
        ),
    }

    if max_in_degree >= 8 and hub_out_degree >= 4:
        return "MULE_HUB", stats

    if cycle_coverage >= 0.6 and internal_transfers_per_account < 2.5:
        return "CIRCULAR_RING", stats

    if len(users) >= 6 and max_device_share >= 5:
        return "SYNTHETIC_CLUSTER", stats

    return "UNCLASSIFIED", stats
