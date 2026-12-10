
from __future__ import annotations

import random
import networkx as nx


def _walks(u: nx.Graph, num_walks: int, walk_len: int, p: float, q: float, seed: int) -> list[list[str]]:
    rng = random.Random(seed)
    adj = {n: list(u.neighbors(n)) for n in u.nodes}
    nbr_set = {n: set(v) for n, v in adj.items()}
    nodes = list(u.nodes)
    walks = []
    for _ in range(num_walks):
        rng.shuffle(nodes)
        for start in nodes:
            walk = [start]
            while len(walk) < walk_len:
                cur = walk[-1]
                nbrs = adj[cur]
                if not nbrs:
                    break
                if len(walk) == 1:
                    walk.append(rng.choice(nbrs))
                    continue
                prev = walk[-2]
                # node2vec bias: return (1/p), stay-near (1), explore-out (1/q)
                w = [1 / p if x == prev else (1.0 if x in nbr_set[prev] else 1 / q) for x in nbrs]
                walk.append(rng.choices(nbrs, weights=w)[0])
            walks.append(walk)
    return walks
