
from __future__ import annotations

import networkx as nx


def pagerank(u: nx.Graph, alpha: float = 0.85) -> dict[str, float]:
    return nx.pagerank(u, alpha=alpha, weight="weight")


def personalized_pagerank(u: nx.Graph, seeds: list[str], alpha: float = 0.85) -> dict[str, float]:
    seeds = [s for s in seeds if s in u]
    if not seeds:
        raise ValueError("no seed nodes found in graph")
    pers = {n: (1.0 / len(seeds) if n in set(seeds) else 0.0) for n in u.nodes}
    return nx.pagerank(u, alpha=alpha, personalization=pers, weight="weight")
