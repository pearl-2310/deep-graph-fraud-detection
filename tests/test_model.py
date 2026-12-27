
import copy

import numpy as np
import pandas as pd

from fraudgraph.models import train as trainer


def test_ring_split_never_leaks_a_ring_across_train_and_test():
    ring = pd.Series(
        ["RING_CIRC_0"] * 5
        + ["RING_CIRC_1"] * 5
        + ["RING_MULE_0"] * 5
        + ["RING_MULE_1"] * 5
        + [None] * 40
    )
    y = pd.Series([1] * 20 + [0] * 40)

    tr, te, test_rings = trainer.split_by_ring(
        ring, y, test_frac=0.5, seed=1
    )

    for r in set(ring.dropna()):
        mask = ring == r
        assert tr[mask].all() or te[mask].all(), (
            f"{r} straddles the split"
        )

    assert not (tr & te).any()
    assert te[y == 1].any() and tr[y == 1].any()


def test_evaluate_perfect_scores():
    m = trainer.evaluate(
        np.array([0, 0, 1, 1]),
        np.array([0.1, 0.2, 0.9, 0.8]),
    )

    assert (
        m["roc_auc"] == 1.0
        and m["precision"] == 1.0
        and m["recall"] == 1.0
    )


def test_features_are_label_free(graphs):
    """No feature may be derived from is_fraud (leakage guard)."""
    from fraudgraph.analytics import communities, cycles, embeddings, metrics
    from fraudgraph.models.features import build_features

    g, u, d = graphs
    part = communities.louvain(u)

    args = lambda uu: (
        uu,
        metrics.node_metrics(uu, 30),
        embeddings.node2vec(
            uu,
            dim=8,
            num_walks=2,
            walk_len=10,
            seed=1,
        ),
        part,
        communities.community_table(uu, part),
        cycles.cycle_participation([], d.nodes),
        cycles.round_trip_table(d),
    )

    f1 = build_features(*args(u))

    u2 = copy.deepcopy(u)
    for n in u2.nodes:
        if "is_fraud" in u2.nodes[n]:
            u2.nodes[n]["is_fraud"] = 1 - u2.nodes[n]["is_fraud"]

    f2 = build_features(*args(u2))

    pd.testing.assert_frame_equal(f1, f2)
