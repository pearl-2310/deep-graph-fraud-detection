"""Week 3: PageRank variants to score reputation / fraud proximity.

* pagerank            - global importance
* personalized_pagerank(seeds) - random walk restarts at the seeds -> "proximity to the seeds"
* fraud_proximity     - PPR seeded with *known fraud* nodes (high = close to known fraud)
* trustrank           - PPR seeded with *known good* nodes (low = far from anything trusted)

IMPORTANT: these use labels. Only seed them with labels you would genuinely have at scoring time
(e.g. confirmed investigator cases), and hold those seeds out when evaluating a model.
"""
from __future__ import annotations

import networkx as nx


def pagerank(u: nx.Graph, alpha: float = 0.85) -> dict[str, float]:
    return nx.pagerank(u, alpha=alpha, weight="weight")
