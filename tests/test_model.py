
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
