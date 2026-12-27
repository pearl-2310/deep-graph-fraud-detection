
"""Train a fraud classifier on graph-derived features (XGBoost; sklearn fallback)."""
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
    """Extract ring type, e.g. RING_CIRC_3 -> CIRC."""
    parts = str(ring_id).split("_")
    return parts[1] if len(parts) > 2 else "OTHER"


def split_by_ring(
    ring_ids: pd.Series,
    y: pd.Series,
    test_frac: float = 0.3,
    seed: int | None = None,
):
    """Hold out complete fraud rings and a random slice of legitimate entities."""
    if not 0 < test_frac < 1:
        raise ValueError("test_frac must be between 0 and 1.")

    ring_ids = ring_ids.reindex(y.index)

    if ((y == 1) & ring_ids.isna()).any():
        raise ValueError("Fraud entities must have ring identifiers.")

    rng = np.random.default_rng(
        settings.seed if seed is None else seed
    )

    by_type: dict[str, list[str]] = {}

    for ring_id in sorted(ring_ids.dropna().unique()):
        by_type.setdefault(ring_type(ring_id), []).append(ring_id)

    test_rings: set[str] = set()

    for rings in by_type.values():
        k = max(1, int(round(len(rings) * test_frac)))

        if len(rings) > 1:
            k = min(k, len(rings) - 1)

        selected = rng.choice(rings, k, replace=False)
        test_rings.update(str(value) for value in selected)

    is_test = np.zeros(len(y), dtype=bool)
    labels = y.to_numpy()
    ring_values = ring_ids.to_numpy()

    fraud_positions = np.flatnonzero(labels == 1)

    if len(fraud_positions):
        fraud_rings = pd.Series(ring_values[fraud_positions])
        is_test[fraud_positions] = (
            fraud_rings.isin(test_rings).to_numpy(dtype=bool)
        )

    legit_positions = np.flatnonzero(labels == 0)
    n_legit_test = int(len(legit_positions) * test_frac)

    if n_legit_test:
        selected_legit = rng.choice(
            legit_positions,
            n_legit_test,
            replace=False,
        )
        is_test[selected_legit] = True

    test_mask = pd.Series(is_test, index=y.index, dtype=bool)
    train_mask = pd.Series(~is_test, index=y.index, dtype=bool)

    return train_mask, test_mask, sorted(test_rings)


def evaluate(y_true, proba, threshold: float = 0.5) -> dict:
    pred = (proba >= threshold).astype(int)

    precision, recall, f1, _ = precision_recall_fscore_support(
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
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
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
    out_dir = Path(out_dir or settings.artifacts_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    y = y.reindex(features.index)
    ring_ids = ring_ids.reindex(features.index)

    if y.isna().any():
        raise ValueError("Missing fraud labels for some feature rows.")

    if ((y == 1) & ring_ids.isna()).any():
        raise ValueError("Fraud entities must have ring identifiers.")

    emb_cols = [
        column
        for column in features.columns
        if column.startswith("emb_")
    ]

    feature_sets = {
        "structural_only": STRUCT_COLS,
        "embeddings_only": emb_cols,
        "embeddings+structural": STRUCT_COLS + emb_cols,
    }

    for name, columns in feature_sets.items():
        if not columns:
            raise ValueError(f"No features available for {name}.")

        missing = [
            column
            for column in columns
            if column not in features.columns
        ]

        if missing:
            raise ValueError(f"Missing columns for {name}: {missing}")

    if y.nunique() != 2:
        raise ValueError("Training requires both fraud and legitimate labels.")

    n_splits = 5
    runs: dict[str, list[dict]] = {
        name: [] for name in feature_sets
    }
    all_test_rings = []

    for i in range(n_splits):
        train_mask, test_mask, test_rings = split_by_ring(
            ring_ids,
            y,
            seed=settings.seed + i,
        )

        if not train_mask.any() or not test_mask.any():
            raise ValueError("A training or testing split is empty.")

        y_train = y.loc[train_mask]
        y_test = y.loc[test_mask]

        if y_train.nunique() != 2 or y_test.nunique() != 2:
            raise ValueError(
                f"Split {i + 1} must contain both classes "
                "in training and testing."
            )

        all_test_rings.append(test_rings)

        n_negative = int((y_train == 0).sum())
        n_positive = int((y_train == 1).sum())
        scale_pos_weight = n_negative / max(1, n_positive)

        for name, columns in feature_sets.items():
            algorithm, classifier = make_classifier(
                scale_pos_weight
            )

            classifier.fit(
                features.loc[train_mask, columns],
                y_train,
            )

            probabilities = classifier.predict_proba(
                features.loc[test_mask, columns]
            )[:, 1]

            runs[name].append(
                evaluate(y_test, probabilities)
            )

    results = {
        "algorithm": algorithm,
        "n_splits": n_splits,
        "test_rings_per_split": all_test_rings,
        "ablation": {},
    }

    for name, split_results in runs.items():
        frame = pd.DataFrame(split_results)

        results["ablation"][name] = {
            **frame.mean().to_dict(),
            **{
                f"{column}_std": float(frame[column].std())
                for column in ("roc_auc", "pr_auc", "recall")
            },
        }

    columns = feature_sets["embeddings+structural"]

    n_negative = int((y == 0).sum())
    n_positive = int((y == 1).sum())
    scale_pos_weight = n_negative / max(1, n_positive)

    final_algorithm, final_classifier = make_classifier(
        scale_pos_weight
    )

    final_classifier.fit(features[columns], y)

    joblib.dump(
        {
            "model": final_classifier,
            "columns": columns,
            "algorithm": final_algorithm,
        },
        out_dir / "model.joblib",
    )

    (out_dir / "metrics.json").write_text(
        json.dumps(results, indent=2)
    )

    scores = pd.Series(
        final_classifier.predict_proba(features[columns])[:, 1],
        index=features.index,
        name="risk",
    )

    return {
        "results": results,
        "scores": scores,
    }
