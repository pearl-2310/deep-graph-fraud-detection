"""Week 2: community detection (Louvain built-in, Leiden if `igraph` + `leidenalg` are installed)."""
from __future__ import annotations

import networkx as nx
import pandas as pd

from fraudgraph.config import settings


def louvain(u: nx.Graph, resolution: float = 1.0) -> dict[str, int]:
    comms = nx.community.louvain_communities(u, weight="weight", resolution=resolution, seed=settings.seed)
    return {n: i for i, c in enumerate(comms) for n in c}


def leiden(u: nx.Graph, resolution: float = 1.0) -> dict[str, int]:
    """Leiden guarantees well-connected communities (Louvain can return disconnected ones)."""
    import igraph as ig
    import leidenalg as la

    nodes = list(u.nodes)
    idx = {n: i for i, n in enumerate(nodes)}
    g = ig.Graph(n=len(nodes), edges=[(idx[a], idx[b]) for a, b in u.edges()])
    g.es["weight"] = [d["weight"] for _, _, d in u.edges(data=True)]
    part = la.find_partition(g, la.RBConfigurationVertexPartition, weights="weight",
                             resolution_parameter=resolution, seed=settings.seed)
    return {nodes[i]: c for c, members in enumerate(part) for i in members}


def detect(u: nx.Graph, method: str = "louvain", **kw) -> dict[str, int]:
    if method == "leiden":
        try:
            return leiden(u, **kw)
        except ImportError:
            print("[warn] igraph/leidenalg not installed - falling back to Louvain")
    return louvain(u, **kw)


def community_table(u: nx.Graph, part: dict[str, int]) -> pd.DataFrame:
    """One row per community: size, density, composition, and (if labels exist) fraud rate."""
    members: dict[int, list[str]] = {}
    for n, c in part.items():
        members.setdefault(c, []).append(n)
    rows = []
    for c, nodes in members.items():
        sub = u.subgraph(nodes)
        kinds = pd.Series([u.nodes[n]["kind"] for n in nodes]).value_counts()
        labelled = [u.nodes[n]["is_fraud"] for n in nodes  if u.nodes[n].get("kind") == "account" and "is_fraud" in u.nodes[n]]
        rows.append({
            "community": c,
            "size": len(nodes),
            "edges": sub.number_of_edges(),
            "density": nx.density(sub) if len(nodes) > 1 else 0.0,
            "n_users": int(kinds.get("user", 0)),
            "n_accounts": int(kinds.get("account", 0)),
            "n_devices": int(kinds.get("device", 0)),
            "n_ips": int(kinds.get("ip", 0)),
            "fraud_rate": float(sum(labelled) / len(labelled)) if labelled else float("nan"),
        })
    return pd.DataFrame(rows).sort_values("size", ascending=False).reset_index(drop=True)
