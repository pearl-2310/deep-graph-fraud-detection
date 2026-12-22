import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from fraudgraph.models import explain


def test_informative_feature_ranks_first():
    rng = np.random.default_rng(0)
    signal = rng.normal(size=400)
    X = pd.DataFrame({"signal": signal, "noise": rng.normal(size=400)})
    y = (signal > 0.5).astype(int)
    model = HistGradientBoostingClassifier(max_iter=50, random_state=0).fit(X, y)
    table = explain.permutation_importance_table(model, X, y, n_repeats=3)
    assert table.feature.iloc[0] == "signal" and len(explain.top_features(table, 1)) == 1
