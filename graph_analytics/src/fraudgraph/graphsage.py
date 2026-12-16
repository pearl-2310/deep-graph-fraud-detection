"""Week 2 (optional, needs `torch` + `torch_geometric`): unsupervised GraphSAGE embeddings.

GraphSAGE is *inductive*: it learns an aggregation function rather than a lookup table, so new nodes can be
embedded from their neighbourhood without retraining - the property that makes real-time scoring possible.

NOTE: written against the PyG 2.x API; not exercised in the sandbox this repo was scaffolded in (no torch there),
so run `python -m fraudgraph.analytics.graphsage` once on your machine and check the loss decreases.
"""
from __future__ import annotations

import networkx as nx
import numpy as np
import pandas as pd
from fraudgraph.config import settings


def graphsage_embeddings(u: nx.Graph, dim: int | None = None, epochs: int = 30, hidden: int = 64) -> pd.DataFrame:
    import torch
    import torch.nn.functional as F
    from torch_geometric.nn import SAGEConv
    from torch_geometric.utils import negative_sampling

    dim = dim or settings.embedding_dim
    torch.manual_seed(settings.seed)
    nodes = list(u.nodes)
    idx = {n: i for i, n in enumerate(nodes)}
    ei = torch.tensor([[idx[a], idx[b]] for a, b in u.edges()] + [[idx[b], idx[a]] for a, b in u.edges()]).t().contiguous()

    # label-free input features: node kind one-hot + log degree
    kinds = ["user", "account", "device", "ip"]
    x = np.zeros((len(nodes), len(kinds) + 1), dtype="float32")
    for n, i in idx.items():
        x[i, kinds.index(u.nodes[n]["kind"])] = 1.0
        x[i, -1] = np.log1p(u.degree(n))
    x = torch.tensor(x)

    class SAGE(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.c1, self.c2 = SAGEConv(x.size(1), hidden), SAGEConv(hidden, dim)

        def forward(self, x, ei):
            return self.c2(F.relu(self.c1(x, ei)), ei)

    model = SAGE()
    opt = torch.optim.Adam(model.parameters(), lr=0.01)
    for ep in range(epochs):
        model.train()
        opt.zero_grad()
        z = model(x, ei)
        neg = negative_sampling(ei, num_nodes=len(nodes), num_neg_samples=ei.size(1))
        pos_s = (z[ei[0]] * z[ei[1]]).sum(-1)
        neg_s = (z[neg[0]] * z[neg[1]]).sum(-1)
        loss = F.binary_cross_entropy_with_logits(torch.cat([pos_s, neg_s]),
                                                  torch.cat([torch.ones_like(pos_s), torch.zeros_like(neg_s)]))
        loss.backward()
        opt.step()
        if ep % 5 == 0:
            print(f"[graphsage] epoch {ep:3d} loss {loss.item():.4f}")
    model.eval()
    with torch.no_grad():
        z = model(x, ei).numpy()
    return pd.DataFrame(z, index=nodes, columns=[f"emb_{i}" for i in range(z.shape[1])])
