"""Week 3: train a fraud classifier on graph-derived features (XGBoost; sklearn fallback)."""
from __future__ import annotations

from fraudgraph.config import settings


def make_classifier(scale_pos_weight: float = 1.0):
    try:
        from xgboost import XGBClassifier

        return "xgboost", XGBClassifier(n_estimators=300, max_depth=5, learning_rate=0.08, subsample=0.9,
                                        colsample_bytree=0.8, scale_pos_weight=scale_pos_weight,
                                        eval_metric="aucpr", random_state=settings.seed, n_jobs=4)
    except ImportError:
        from sklearn.ensemble import HistGradientBoostingClassifier

        return "sklearn-hgb", HistGradientBoostingClassifier(max_iter=300, learning_rate=0.08, max_depth=5,
                                                            class_weight="balanced", random_state=settings.seed)


def ring_type(ring_id: str) -> str:
    """'RING_CIRC_3' -> 'CIRC'. On real data replace with your own typology / case-id grouping."""
    parts = str(ring_id).split("_")
    return parts[1] if len(parts) > 2 else "OTHER"
