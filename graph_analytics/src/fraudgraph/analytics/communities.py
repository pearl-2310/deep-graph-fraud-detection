
from __future__ import annotations

import networkx as nx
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
