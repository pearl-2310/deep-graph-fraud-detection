"""Model explainability helpers."""
from __future__ import annotations

import pandas as pd
from sklearn.inspection import permutation_importance


def permutation_importance_table(model, X: pd.DataFrame, y, n_repeats: int = 5, seed: int = 42) -> pd.DataFrame:
    """Drop in PR-AUC when one feature is shuffled; works for any fitted scikit-learn-style classifier."""
    r = permutation_importance(model, X, y, n_repeats=n_repeats, random_state=seed, scoring="average_precision")
    return (pd.DataFrame({"feature": X.columns, "importance": r.importances_mean, "std": r.importances_std})
            .sort_values("importance", ascending=False).reset_index(drop=True))


def top_features(table: pd.DataFrame, k: int = 10) -> pd.DataFrame:
    return table.head(k)
