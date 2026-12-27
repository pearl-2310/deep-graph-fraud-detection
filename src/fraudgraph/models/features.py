"""Week 3: label-free feature engineering for entities (users + accounts).

All features come from graph structure only - nothing here reads `is_fraud`, so there is no label leakage.
"""
from __future__ import annotations

import networkx as nx
import pandas as pd

from fraudgraph.graph.build import ENTITY_KINDS

STRUCT_COLS = ["degree", "weighted_degree", "betweenness", "clustering", "is_account",
               "comm_size", "comm_density", "comm_n_accounts",
               "max_device_share", "max_ip_share", "n_cycles", "round_trip_ratio"]


def shared_infra(u: nx.Graph) -> pd.DataFrame:
    """Max number of *other* users sharing a device / IP with each entity (accounts inherit from their owner)."""
    rows = {}
    for n, d in u.nodes(data=True):
        if d["kind"] != "user":
            continue
        dev = max([u.degree(x) - 1 for x in u[n] if u.nodes[x]["kind"] == "device"] or [0])
        ip = max([u.degree(x) - 1 for x in u[n] if u.nodes[x]["kind"] == "ip"] or [0])
        rows[n] = (dev, ip)
    for n, d in u.nodes(data=True):
        if d["kind"] == "account":
            owners = [x for x in u[n] if u.nodes[x]["kind"] == "user"]
            rows[n] = rows[owners[0]] if owners else (0, 0)
    return pd.DataFrame.from_dict(rows, orient="index", columns=["max_device_share", "max_ip_share"])


def build_features(u: nx.Graph, metrics: pd.DataFrame, emb: pd.DataFrame, part: dict[str, int],
                   comm_table: pd.DataFrame, n_cycles: pd.Series, round_trip: pd.DataFrame) -> pd.DataFrame:
    ents = [n for n, d in u.nodes(data=True) if d["kind"] in ENTITY_KINDS]
    df = metrics.loc[ents, ["degree", "weighted_degree", "betweenness", "clustering"]].copy()
    df["is_account"] = [int(u.nodes[n]["kind"] == "account") for n in ents]

    ct = comm_table.set_index("community")
    comm = pd.Series({n: part[n] for n in ents})
    df["comm_size"] = comm.map(ct["size"]).values
    df["comm_density"] = comm.map(ct["density"]).values
    df["comm_n_accounts"] = comm.map(ct["n_accounts"]).values

    df = df.join(shared_infra(u).reindex(ents).fillna(0))

    # cycles live on accounts; users inherit the sum over the accounts they own
    cyc = pd.Series(0, index=ents, dtype=float)
    rtr = pd.Series(0.0, index=ents)
    for n in ents:
        if u.nodes[n]["kind"] == "account":
            cyc[n] = n_cycles.get(n, 0)
            rtr[n] = round_trip["round_trip_ratio"].get(n, 0.0) if len(round_trip) else 0.0
    for n in ents:
        if u.nodes[n]["kind"] == "user":
            owned = [x for x in u[n] if u.nodes[x]["kind"] == "account"]
            cyc[n] = sum(cyc[x] for x in owned)
            rtr[n] = max([rtr[x] for x in owned] or [0.0])
    df["n_cycles"], df["round_trip_ratio"] = cyc, rtr
    return df.join(emb.loc[ents])
