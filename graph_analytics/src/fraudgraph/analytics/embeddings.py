
from __future__ import annotations

import random
from collections import defaultdict
import networkx as nx
import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import svds
from fraudgraph.config import settings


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


def _ppmi_svd(walks: list[list[str]], nodes: list[str], dim: int, window: int) -> np.ndarray:
    idx = {n: i for i, n in enumerate(nodes)}
    counts: dict[tuple[int, int], float] = defaultdict(float)
    for w in walks:
        ids = [idx[x] for x in w]
        for i, a in enumerate(ids):
            for j in range(max(0, i - window), min(len(ids), i + window + 1)):
                if i != j:
                    counts[(a, ids[j])] += 1.0
    rows, cols = zip(*counts.keys())
    m = sp.csr_matrix((list(counts.values()), (rows, cols)), shape=(len(nodes), len(nodes)))
    total = m.sum()
    rs = np.asarray(m.sum(1)).ravel() + 1e-12
    cs = (np.asarray(m.sum(0)).ravel() ** 0.75)
    cs = cs / cs.sum() * total + 1e-12
    m = m.tocoo()
    pmi = np.log(np.maximum(m.data * total / (rs[m.row] * cs[m.col]), 1e-12))
    keep = pmi > 0
    ppmi = sp.csr_matrix((pmi[keep], (m.row[keep], m.col[keep])), shape=m.shape)
    k = min(dim, len(nodes) - 2)
    uu, s, _ = svds(ppmi, k=k, random_state=settings.seed)
    return uu * np.sqrt(s)
