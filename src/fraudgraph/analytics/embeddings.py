"""Week 2: structural vector embeddings.

* ``node2vec``  - biased random walks (p, q) + skip-gram. Uses `gensim` if installed, otherwise a
                  dependency-free fallback (SVD of the shifted-PPMI walk co-occurrence matrix, which is
                  the matrix DeepWalk/node2vec implicitly factorise).
* GraphSAGE     - see `graphsage.py` (PyTorch Geometric; inductive, so it can embed unseen nodes).
"""
from __future__ import annotations

import random
from collections import defaultdict

import networkx as nx
import numpy as np
import pandas as pd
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


def node2vec(u: nx.Graph, dim: int | None = None, num_walks: int = 10, walk_len: int = 30,
             p: float = 1.0, q: float = 0.5, window: int = 5, seed: int | None = None) -> pd.DataFrame:
    """Return a DataFrame (index = node id, columns emb_0..emb_{dim-1}). q<1 favours exploring outward (structural roles)."""
    dim = dim or settings.embedding_dim
    seed = settings.seed if seed is None else seed
    nodes = list(u.nodes)
    walks = _walks(u, num_walks, walk_len, p, q, seed)
    try:
        from gensim.models import Word2Vec

        m = Word2Vec(walks, vector_size=dim, window=window, min_count=0, sg=1, workers=4, epochs=5, seed=seed)
        mat = np.vstack([m.wv[n] for n in nodes])
    except ImportError:
        mat = _ppmi_svd(walks, nodes, dim, window)
        if mat.shape[1] < dim:  # tiny graphs
            mat = np.hstack([mat, np.zeros((mat.shape[0], dim - mat.shape[1]))])
    return pd.DataFrame(mat, index=nodes, columns=[f"emb_{i}" for i in range(mat.shape[1])])


def embedding_sanity(emb: pd.DataFrame, u: nx.Graph, n_pairs: int = 2000) -> dict:
    """Validation (mid-project review item): linked nodes should be closer than random pairs."""
    rng = np.random.default_rng(settings.seed)
    z = emb.div(np.linalg.norm(emb.values, axis=1) + 1e-12, axis=0)
    edges = list(u.edges())
    pick = rng.choice(len(edges), min(n_pairs, len(edges)), replace=False)
    linked = np.mean([float(z.loc[edges[i][0]] @ z.loc[edges[i][1]]) for i in pick])
    nodes = list(emb.index)
    rand = np.mean([float(z.loc[nodes[a]] @ z.loc[nodes[b]])
                    for a, b in rng.integers(0, len(nodes), (n_pairs, 2)) if a != b])
    return {"mean_cosine_linked": float(linked), "mean_cosine_random": float(rand),
            "passes": bool(linked > rand + 0.05)}
