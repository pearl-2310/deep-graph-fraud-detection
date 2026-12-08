"""Week 3: circular movement of funds (layering / round-tripping).

Three complementary detectors on the account->account money-flow graph:

1. ``find_cycles``       - bounded simple cycles whose timestamps are *ordered* (money can really go around)
                           and whose value is *retained* (each hop passes on most of the money).
2. ``round_trip_flow``   - max-flow from a node's outgoing edges back to its incoming edges: how much
                           money can leave an account and return to it through the rest of the network?
3. ``suspicious_sccs``   - strongly connected components (every account reachable from every other).
"""
from __future__ import annotations

import networkx as nx
import pandas as pd


def _retention(amounts: list[float]) -> float:
    """Worst hop-to-hop size ratio along the cycle, from the best possible starting hop (so the result
    does not depend on which node the enumeration happened to start from). Capped at 1."""
    n = len(amounts)
    best = 0.0
    for s in range(n):
        worst = min(amounts[(s + i + 1) % n] / amounts[(s + i) % n] for i in range(n - 1))
        best = max(best, worst)
    return min(1.0, best)


def _time_feasible(first: list[int], last: list[int]) -> bool:
    """Could one unit of money travel hop 0 -> 1 -> ... in time order, for some choice of starting hop?
    Each hop is only known as a [first_ts, last_ts] window, so we greedily track the earliest feasible time."""
    n = len(first)
    for s in range(n):
        cur = first[s]
        ok = True
        for i in range(1, n):
            h = (s + i) % n
            if last[h] < cur:
                ok = False
                break
            cur = max(cur, first[h])
        if ok:
            return True
    return False


def find_cycles(d: nx.DiGraph, max_len: int = 8, min_retention: float = 0.6,
                max_scc_size: int = 500) -> list[dict]:
    """Bounded, time-feasible, value-retaining cycles.

    * Only SCCs with 3..max_scc_size nodes are searched (cycle enumeration is exponential; for a
      giant SCC run it on a community-restricted subgraph or use a streaming/GDS approach instead).
    * `retention` = worst ratio of consecutive hop sizes along the cycle, from the best start hop (capped at 1).
      Laundering loops pass on most of the money (retention close to 1); random reciprocal
      payments between friends do not.
    """
    out, seen = [], set()
    for comp in nx.strongly_connected_components(d):
        if not (3 <= len(comp) <= max_scc_size):
            continue
        sub = d.subgraph(comp)
        for cyc in nx.simple_cycles(sub, length_bound=max_len):
            if len(cyc) < 3:
                continue
            key = frozenset(cyc)
            if key in seen:
                continue
            hops = [(cyc[i], cyc[(i + 1) % len(cyc)]) for i in range(len(cyc))]
            amounts = [sub[a][b]["weight"] / sub[a][b]["count"] for a, b in hops]
            retention = _retention(amounts)
            if retention < min_retention:
                continue
            if not _time_feasible([sub[a][b]["first_ts"] for a, b in hops],
                                  [sub[a][b]["last_ts"] for a, b in hops]):
                continue
            seen.add(key)
            out.append({"nodes": cyc, "length": len(cyc), "total_amount": float(sum(amounts)),
                        "retention": float(retention)})
    return out


def find_cycles_in_communities(d: nx.DiGraph, part: dict[str, int], **kw) -> list[dict]:
    """Run the cycle search inside each community's transfer subgraph.

    Real rings are often wired into the giant SCC (via camouflage payments), which `find_cycles` skips
    for speed. Community detection first shrinks the search space, so cycles are still found.
    """
    by_comm: dict[int, list[str]] = {}
    for n in d.nodes:
        if n in part:
            by_comm.setdefault(part[n], []).append(n)
    out, seen = [], set()
    for nodes in by_comm.values():
        if len(nodes) < 3:
            continue
        for c in find_cycles(d.subgraph(nodes), **kw):
            key = frozenset(c["nodes"])
            if key not in seen:
                seen.add(key)
                out.append(c)
    return out


def all_cycles(d: nx.DiGraph, part: dict[str, int] | None = None, **kw) -> list[dict]:
    """Global (small-SCC) search + community-restricted search, de-duplicated."""
    res = find_cycles(d, **kw)
    seen = {frozenset(c["nodes"]) for c in res}
    if part:
        for c in find_cycles_in_communities(d, part, **kw):
            if frozenset(c["nodes"]) not in seen:
                res.append(c)
    return res


def cycle_participation(cycles: list[dict], nodes) -> pd.Series:
    s = pd.Series(0, index=list(nodes), dtype=int)
    for c in cycles:
        for n in c["nodes"]:
            if n in s.index:
                s[n] += 1
    return s.rename("n_cycles")


def round_trip_flow(d: nx.DiGraph, node: str) -> float:
    """Max flow from `node` back to `node` (node split into source `out` / sink `in`)."""
    f = nx.DiGraph()
    src, snk = ("src", node), ("snk", node)
    for a, b, w in d.edges(data="weight"):
        a2 = src if a == node else a
        b2 = snk if b == node else b
        if a2 == src and b2 == snk:
            continue
        f.add_edge(a2, b2, capacity=w)
    if src not in f or snk not in f:
        return 0.0
    value, _ = nx.maximum_flow(f, src, snk)
    return float(value)


def round_trip_table(d: nx.DiGraph, max_scc: int = 60) -> pd.DataFrame:
    """Round-trip flow for every account that sits in a non-trivial SCC (skips giant SCCs for speed)."""
    rows = []
    for comp in nx.strongly_connected_components(d):
        if not (3 <= len(comp) <= max_scc):
            continue
        sub = d.subgraph(comp)
        for n in comp:
            out_w = sum(w for _, _, w in sub.out_edges(n, data="weight"))
            rt = round_trip_flow(sub, n)
            rows.append({"account": n, "round_trip_flow": rt, "round_trip_ratio": rt / out_w if out_w else 0.0})
    return pd.DataFrame(rows).set_index("account") if rows else pd.DataFrame(
        columns=["round_trip_flow", "round_trip_ratio"])


def suspicious_sccs(d: nx.DiGraph, min_size: int = 3) -> list[set]:
    return [c for c in nx.strongly_connected_components(d) if len(c) >= min_size]
