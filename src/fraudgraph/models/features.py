"""Week 3: label-free feature engineering for entities (users + accounts).

All features come from graph structure only - nothing here reads `is_fraud`, so there is no label leakage.
"""
from __future__ import annotations

import networkx as nx
import pandas as pd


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
