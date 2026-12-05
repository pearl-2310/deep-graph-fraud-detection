
from __future__ import annotations

import networkx as nx
from fraudgraph.config import settings


def louvain(u: nx.Graph, resolution: float = 1.0) -> dict[str, int]:
    comms = nx.community.louvain_communities(u, weight="weight", resolution=resolution, seed=settings.seed)
    return {n: i for i, c in enumerate(comms) for n in c}
