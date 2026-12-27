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
import pandas as pd


def pagerank(u: nx.Graph, alpha: float = 0.85) -> dict[str, float]:
    return nx.pagerank(u, alpha=alpha, weight="weight")


def personalized_pagerank(u: nx.Graph, seeds: list[str], alpha: float = 0.85) -> dict[str, float]:
    seeds = [s for s in seeds if s in u]
    if not seeds:
        raise ValueError("no seed nodes found in graph")
    pers = {n: (1.0 / len(seeds) if n in set(seeds) else 0.0) for n in u.nodes}
    return nx.pagerank(u, alpha=alpha, personalization=pers, weight="weight")


def risk_scores(u: nx.Graph, fraud_seeds: list[str], good_seeds: list[str]) -> pd.DataFrame:
    """Combined reputation table. `risk_rank` in [0,1]: 1 = closest to fraud & least trusted."""
    pr = pagerank(u)
    fp = personalized_pagerank(u, fraud_seeds)
    tr = personalized_pagerank(u, good_seeds)
    df = pd.DataFrame({"pagerank": pr, "fraud_proximity": fp, "trust": tr})
    df["risk_rank"] = (df["fraud_proximity"].rank(pct=True) + (1 - df["trust"].rank(pct=True))) / 2
    return df
