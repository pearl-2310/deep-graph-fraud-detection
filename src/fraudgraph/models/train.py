
"""Week 3: train a fraud classifier on graph-derived features (XGBoost; sklearn fallback)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    precision_recall_fscore_support,
    roc_auc_score,
)
from fraudgraph.config import settings


def make_classifier(scale_pos_weight: float = 1.0):
    try:
        from xgboost import XGBClassifier

        return "xgboost", XGBClassifier(
            n_estimators=300,
            max_depth=5,
            learning_rate=0.08,
            subsample=0.9,
            colsample_bytree=0.8,
            scale_pos_weight=scale_pos_weight,
            eval_metric="aucpr",
            random_state=settings.seed,
            n_jobs=4,
        )
    except ImportError:
        from sklearn.ensemble import HistGradientBoostingClassifier

        return "sklearn-hgb", HistGradientBoostingClassifier(
            max_iter=300,
            learning_rate=0.08,
            max_depth=5,
            class_weight="balanced",
            random_state=settings.seed,
        )


def ring_type(ring_id: str) -> str:
    """'RING_CIRC_3' -> 'CIRC'. On real data replace with your own typology / case-id grouping."""
    parts = str(ring_id).split("_")
    return parts[1] if len(parts) > 2 else "OTHER"


def split_by_ring(
    ring_ids: pd.Series,
    y: pd.Series,
    test_frac: float = 0.3,
    seed: int | None = None,
):
    """Hold out whole fraud rings (stratified by ring type, plus a random slice of legit nodes).

    This measures generalisation to unseen syndicates. A plain random node split
    leaks ring neighbours between train and test and gives inflated scores.
    """
    rng = np.random.default_rng(
        settings.seed if seed is None else seed
    )

    by_type: dict[str, list[str]] = {}

    for r in sorted(ring_ids.dropna().unique()):
        by_type.setdefault(ring_type(r), []).append(r)

    test_rings: set[str] = set()

    for rings in by_type.values():
        k = max(1, int(round(len(rings) * test_frac)))

        if len(rings) > 1:
            k = min(k, len(rings) - 1)

        test_rings |= {
            str(x) for x in rng.choice(rings, k, replace=False)
        }

    # Keep the test mask explicitly Boolean.
    is_test = pd.Series(False, index=y.index, dtype=bool)

    fraud_mask = y == 1

    # Hold out all records belonging to selected fraud rings.
    is_test.loc[fraud_mask] = (
        ring_ids.loc[fraud_mask]
        .isin(test_rings)
        .to_numpy(dtype=bool)
    )

    # Randomly hold out a portion of legitimate records.
    legit_idx = y.index[~fraud_mask]

    selected_legit = rng.choice(
        legit_idx,
        int(len(legit_idx) * test_frac),
        replace=False,
    )

    is_test.loc[selected_legit] = True

    # Return Boolean training and testing masks.
    return ~is_test, is_test, sorted(test_rings)


def evaluate(y_true, proba, threshold: float = 0.5) -> dict:
    """Calculate classification metrics at the supplied probability threshold."""
    y_true = np.asarray(y_true)
    proba = np.asarray(proba, dtype=float)

    pred = (proba >= threshold).astype(int)

    p, r, f, _ = precision_recall_fscore_support(
        y_true,
        pred,
        average="binary",
        zero_division=0,
    )

    tn, fp, fn, tp = confusion_matrix(
        y_true,
        pred,
        labels=[0, 1],
    ).ravel()

    return {
        "roc_auc": float(roc_auc_score(y_true, proba)),
        "pr_auc": float(average_precision_score(y_true, proba)),
        "precision": float(p),
        "recall": float(r),
        "f1": float(f),
        "tp": int(tp),
        "fp": int(fp),
        "fn": int(fn),
        "tn": int(tn),
    }
