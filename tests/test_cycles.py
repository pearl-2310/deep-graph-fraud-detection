"""Tests for the circular-flow detectors (time-ordered cycles, value retention, max-flow round trip)."""
import networkx as nx

from fraudgraph.analytics import communities, cycles


def _ring(n=5, amount=1000.0, decay=0.97, t0=0):
    d = nx.DiGraph()
    for i in range(n):
        amount *= decay
        d.add_edge(f"a{i}", f"a{(i + 1) % n}", weight=amount, count=1, first_ts=t0 + i * 100, last_ts=t0 + i * 100)
    return d


def test_detects_time_ordered_value_retaining_cycle():
    found = cycles.find_cycles(_ring())
    assert len(found) == 1 and found[0]["length"] == 5 and found[0]["retention"] > 0.9


def test_ignores_cycle_that_loses_value():
    assert cycles.find_cycles(_ring(decay=0.3)) == []


def test_ignores_time_infeasible_cycle():
    d = _ring()
    # every hop happens strictly BEFORE the previous one, so money cannot travel around the loop in order
    for i in range(5):
        a, b = f"a{i}", f"a{(i + 1) % 5}"
        d[a][b]["first_ts"] = d[a][b]["last_ts"] = 500 - i * 100
    assert cycles.find_cycles(d) == []


def test_round_trip_flow_equals_ring_bottleneck():
    d = _ring(amount=1000)
    bottleneck = min(w for *_, w in d.edges(data="weight"))
    assert abs(cycles.round_trip_flow(d, "a0") - bottleneck) < 1e-6


def test_planted_rings_are_found(graphs):
    g, u, d = graphs
    part = communities.louvain(u)
    found = cycles.all_cycles(d, part)
    rings = {g.nodes[c["nodes"][0]].get("ring_id") for c in found}
    assert any(isinstance(r, str) and r.startswith("RING_CIRC") for r in rings)
