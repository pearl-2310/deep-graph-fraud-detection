
"""Fraud typologies, graph artifact loading, and cluster classification."""

from __future__ import annotations

import json
import math
import pickle
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import networkx as nx
import pandas as pd

from fraudgraph.config import settings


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

    internal = d.subgraph(accounts)
    account_count = len(accounts)
    internal_transfers_per_account = (
        internal.number_of_edges() / account_count if account_count else 0.0
    )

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


def _load_scores(artifacts_dir: Path, graph_nodes: set[str]) -> pd.Series:
    """Load and validate entity risk scores from scores.csv."""
    scores_path = artifacts_dir / "scores.csv"

    if not scores_path.is_file():
        raise FileNotFoundError(
            f"Score artifact does not exist: {scores_path}"
        )

    try:
        score_data = pd.read_csv(scores_path, index_col="id")
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        raise ValueError(
            f"Unable to read score artifact: {scores_path}"
        ) from exc

    if score_data.empty:
        raise ValueError("Score artifact must not be empty.")

    if "risk" not in score_data.columns:
        raise ValueError("Score artifact must contain a 'risk' column.")

    if not score_data.index.is_unique:
        raise ValueError("Score artifact contains duplicate entity IDs.")

    if not all(
        isinstance(node, str) and node.strip()
        for node in score_data.index
    ):
        raise ValueError("Score artifact contains invalid entity IDs.")

    try:
        risk_scores = pd.to_numeric(score_data["risk"], errors="raise")
    except (ValueError, TypeError) as exc:
        raise ValueError("Risk scores must be numeric.") from exc

    if risk_scores.isna().any():
        raise ValueError("Risk scores must not contain missing values.")

    if not all(math.isfinite(float(score)) for score in risk_scores):
        raise ValueError("Risk scores must contain only finite values.")

    if ((risk_scores < 0) | (risk_scores > 1)).any():
        raise ValueError("Risk scores must be between 0 and 1.")

    unknown_ids = set(risk_scores.index).difference(graph_nodes)
    if unknown_ids:
        raise ValueError(
            "Score artifact contains entity IDs missing from the graph: "
            f"{sorted(unknown_ids)}"
        )

    return risk_scores.astype(float)


def _load_cycles(artifacts_dir: Path) -> list[dict[str, Any]]:
    """Load and validate cycle information from cycles.json.

    Expected schema: a JSON list of objects containing a 'nodes' list.
    """
    cycles_path = artifacts_dir / "cycles.json"

    if not cycles_path.is_file():
        raise FileNotFoundError(
            f"Cycle artifact does not exist: {cycles_path}"
        )

    try:
        cycles = json.loads(cycles_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(
            f"Unable to read cycle artifact: {cycles_path}"
        ) from exc

    if not isinstance(cycles, list):
        raise ValueError("Cycle artifact must contain a JSON list.")

    for index, cycle in enumerate(cycles):
        if not isinstance(cycle, dict):
            raise ValueError(
                f"Cycle at index {index} must be a JSON object."
            )

        nodes = cycle.get("nodes")

        if not isinstance(nodes, list):
            raise ValueError(
                f"Cycle at index {index} must contain a 'nodes' list."
            )

        if not all(
            isinstance(node, str) and node.strip()
            for node in nodes
        ):
            raise ValueError(
                f"Cycle at index {index} contains invalid node IDs."
            )

    return cycles


def build_clusters(
    artifacts_dir: Path,
    threshold: float | None = None,
    min_size: int = 3,
) -> list[dict[str, Any]]:
    """Build deterministic clusters from entities flagged by their risk scores.

    Connected components are formed from the undirected graph after filtering
    entities using the configured fraud threshold.

    Args:
        artifacts_dir: Directory containing graph.pkl, scores.csv and cycles.json.
        threshold: Risk threshold in [0, 1]. Defaults to FG_FRAUD_THRESHOLD.
        min_size: Minimum number of flagged entities required for a cluster.

    Returns:
        Clusters sorted by descending mean risk and then descending size.
        Each cluster includes a deterministic cluster ID and structural
        classification.

    Note:
        planted_ring is synthetic-data ground-truth metadata. It is diagnostic
        only and must not be interpreted as a model prediction or used as a
        production fraud signal.
    """
    artifacts_dir = Path(artifacts_dir)

    if not artifacts_dir.is_dir():
        raise FileNotFoundError(
            f"Artifact directory does not exist: {artifacts_dir}"
        )

    if threshold is None:
        threshold = settings.fraud_threshold

    if (
        isinstance(threshold, bool)
        or not isinstance(threshold, (int, float))
        or not math.isfinite(float(threshold))
        or not 0 <= threshold <= 1
    ):
        raise ValueError("threshold must be a finite number between 0 and 1.")

    if isinstance(min_size, bool) or not isinstance(min_size, int) or min_size < 1:
        raise ValueError("min_size must be a positive integer.")

    undirected, transfers = _load_graph(artifacts_dir)

    if not isinstance(transfers, nx.DiGraph):
        raise ValueError(
            "'transfers' must be a directed NetworkX graph for cluster classification."
        )

    scores = _load_scores(artifacts_dir, set(undirected.nodes))
    cycles = _load_cycles(artifacts_dir)

    flagged = set(scores[scores >= threshold].index)

    if not flagged:
        return []

    flagged_graph = undirected.subgraph(flagged)

    components = [
        set(component)
        for component in nx.connected_components(flagged_graph)
        if len(component) >= min_size
    ]

    clusters: list[dict[str, Any]] = []

    for members in components:
        cluster_type, stats = classify(
            undirected,
            transfers,
            members,
            cycles,
        )

        ordered_members = sorted(members)
        member_scores = scores.loc[ordered_members]

        ring_ids = [
            undirected.nodes[node].get("ring_id")
            for node in ordered_members
            if undirected.nodes[node].get("ring_id") is not None
        ]

        planted_ring = None

        if ring_ids:
            ring_counts = pd.Series(ring_ids).value_counts()
            highest_count = ring_counts.max()
            planted_ring = sorted(
                str(ring_id)
                for ring_id, count in ring_counts.items()
                if count == highest_count
            )[0]

        clusters.append(
            {
                "members": ordered_members,
                "type": cluster_type,
                "mean_risk": float(member_scores.mean()),
                **stats,
                "planted_ring": planted_ring,
            }
        )

    clusters.sort(
        key=lambda cluster: (
            -cluster["mean_risk"],
            -len(cluster["members"]),
            cluster["members"],
        )
    )

    for index, cluster in enumerate(clusters):
        cluster["cluster_id"] = f"C{index:03d}"

    return clusters
