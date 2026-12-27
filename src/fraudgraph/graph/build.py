"""Week 1: relational tables -> property graph (NetworkX), the in-memory twin of the Neo4j model.

Node kinds : user | account | device | ip
Edge rels  : OWNS (user->account), USES_DEVICE (user->device), USES_IP (user->ip),
             TRANSFER (account->account, one edge per transaction, with amount/timestamp)
"""
from __future__ import annotations

import networkx as nx
import pandas as pd

ENTITY_KINDS = ("user", "account")  # labelled entities the model scores


def build_property_graph(t: dict[str, pd.DataFrame]) -> nx.MultiDiGraph:
    g = nx.MultiDiGraph()
    for r in t["users"].itertuples():
        g.add_node(r.user_id, kind="user", is_fraud=int(r.is_fraud), ring_id=r.ring_id)
    for r in t["accounts"].itertuples():
        g.add_node(r.account_id, kind="account", is_fraud=int(r.is_fraud), ring_id=r.ring_id)
    for r in t["devices"].itertuples():
        g.add_node(r.device_id, kind="device")
    for r in t["ip_addresses"].itertuples():
        g.add_node(r.ip_id, kind="ip")

    for r in t["accounts"].itertuples():
        g.add_edge(r.user_id, r.account_id, rel="OWNS")
    for r in t["user_device"].itertuples():
        g.add_edge(r.user_id, r.device_id, rel="USES_DEVICE")
    for r in t["user_ip"].itertuples():
        g.add_edge(r.user_id, r.ip_id, rel="USES_IP")
    for r in t["transactions"].itertuples():
        g.add_edge(r.src_account, r.dst_account, rel="TRANSFER",
                   amount=float(r.amount), timestamp=int(r.timestamp))
    return g


def undirected_simple(g: nx.MultiDiGraph) -> nx.Graph:
    """Collapse to a simple undirected graph (edge weight = number of parallel edges).
    Used for community detection, embeddings and centrality."""
    u = nx.Graph()
    u.add_nodes_from(g.nodes(data=True))
    for a, b in g.edges():
        if a == b:
            continue
        if u.has_edge(a, b):
            u[a][b]["weight"] += 1
        else:
            u.add_edge(a, b, weight=1)
    return u


def transfer_digraph(g: nx.MultiDiGraph) -> nx.DiGraph:
    """Account->account money-flow graph; parallel transfers aggregated.
    Edge attrs: weight (total amount), count, first_ts, last_ts."""
    d = nx.DiGraph()
    for a, b, data in g.edges(data=True):
        if data.get("rel") != "TRANSFER" or a == b:
            continue
        if d.has_edge(a, b):
            e = d[a][b]
            e["weight"] += data["amount"]
            e["count"] += 1
            e["first_ts"] = min(e["first_ts"], data["timestamp"])
            e["last_ts"] = max(e["last_ts"], data["timestamp"])
        else:
            d.add_edge(a, b, weight=data["amount"], count=1,
                       first_ts=data["timestamp"], last_ts=data["timestamp"])
    for n in d.nodes:
        d.nodes[n].update(g.nodes[n])
    return d


def labels(g: nx.Graph) -> dict[str, int]:
    return {n: int(d["is_fraud"]) for n, d in g.nodes(data=True) if d.get("kind") in ENTITY_KINDS}
