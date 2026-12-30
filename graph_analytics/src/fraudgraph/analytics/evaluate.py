from __future__ import annotations

from collections import Counter


def ring_recovery(part: dict, ring_ids: dict) -> dict[str, float]:
    """For each ring: the fraction of its members that sit in the ring's most common community."""
    by_ring: dict[str, list] = {}
    for n, r in ring_ids.items():
        if isinstance(r, str) and n in part:
            by_ring.setdefault(r, []).append(n)
    return {r: Counter(part[n] for n in nodes).most_common(1)[0][1] / len(nodes) for r, nodes in by_ring.items()}


def mean_ring_recovery(part: dict, ring_ids: dict) -> float:
    vals = list(ring_recovery(part, ring_ids).values())
    return sum(vals) / len(vals) if vals else 0.0


def community_purity(part: dict, ring_ids: dict) -> float:
    """Among ring members, the share that sit in a community dominated by their own ring (1.0 = no mixing of rings)."""
    by_comm: dict[int, list[str]] = {}
    for n, r in ring_ids.items():
        if isinstance(r, str) and n in part:
            by_comm.setdefault(part[n], []).append(r)
    total = sum(len(v) for v in by_comm.values())
    return sum(Counter(v).most_common(1)[0][1] for v in by_comm.values()) / total if total else 0.0
