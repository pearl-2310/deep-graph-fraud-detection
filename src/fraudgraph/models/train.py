
"""Week 3: train a fraud classifier on graph-derived features (XGBoost; sklearn fallback)."""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    precision_recall_fscore_support,
    roc_auc_score,
)

from fraudgraph.config import settings
from fraudgraph.models.features import STRUCT_COLS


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
    """'RING_CIRC_3' -> 'CIRC'."""
    parts = str(ring_id).split("_")
    return parts[1] if len(parts) > 2 else "OTHER"


def split_by_ring(
    ring_ids: pd.Series,
    y: pd.Series,
    test_frac: float = 0.3,
    seed: int | None = None,
):
    """Hold out whole fraud rings plus a random slice of legitimate records."""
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


def train(
    features: pd.DataFrame,
    y: pd.Series,
    ring_ids: pd.Series,
    out_dir: Path | None = None,
) -> dict:
    """Compare feature groups across repeated ring-held-out splits and save a final model."""
    out_dir = Path(out_dir or settings.artifacts_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    emb_cols = [
        c for c in features.columns
        if c.startswith("emb_")
    ]

    feature_sets = {
        "structural_only": STRUCT_COLS,
        "embeddings_only": emb_cols,
        "embeddings+structural": STRUCT_COLS + emb_cols,
    }

    n_splits = 5
    runs: dict[str, list[dict]] = {
        name: [] for name in feature_sets
    }
    all_test_rings = []

    for i in range(n_splits):
        tr, te, test_rings = split_by_ring(
            ring_ids.reindex(features.index),
            y.reindex(features.index),
            seed=settings.seed + i,
        )

        all_test_rings.append(test_rings)

        spw = float(
            (y[tr] == 0).sum()
            / max(1, (y[tr] == 1).sum())
        )

        for name, cols in feature_sets.items():
            algo, clf = make_classifier(spw)

            clf.fit(
                features.loc[tr, cols],
                y[tr],
            )

            probabilities = clf.predict_proba(
                features.loc[te, cols]
            )[:, 1]

            runs[name].append(
                evaluate(y[te], probabilities)
            )

    results = {
        "algorithm": algo,
        "n_splits": n_splits,
        "test_rings_per_split": all_test_rings,
        "ablation": {},
    }

    for name, rs in runs.items():
        df = pd.DataFrame(rs)

        results["ablation"][name] = {
            **df.mean().to_dict(),
            **{
                f"{c}_std": float(df[c].std())
                for c in ("roc_auc", "pr_auc", "recall")
            },
        }

    # Refit the final model on all labelled data.
    cols = feature_sets["embeddings+structural"]

    spw = float(
        (y == 0).sum()
        / max(1, (y == 1).sum())
    )

    _, clf = make_classifier(spw)
    clf.fit(features[cols], y)

    joblib.dump(
        {
            "model": clf,
            "columns": cols,
            "algorithm": algo,
        },
        out_dir / "model.joblib",
    )

    (out_dir / "metrics.json").write_text(
        json.dumps(results, indent=2)
    )

    scores = pd.Series(
        clf.predict_proba(features[cols])[:, 1],
        index=features.index,
        name="risk",
    )

    return {
        "results": results,
        "scores": scores,
    }
