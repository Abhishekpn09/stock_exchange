"""Step 2: teach a model to guess where the price goes in the next 50 steps.

Learns on days 0-59, compares three kinds of model on days 60-79.
"""
import json
from pathlib import Path

import duckdb
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from bot import FEATURES
from simulate import TRAIN_DAYS

HERE = Path(__file__).parent


def score(guess, truth):
    moved = truth != 0
    return {"correlation": round(float(np.corrcoef(guess, truth)[0, 1]), 3),
            "right_direction": round(float(((guess > 0) == (truth > 0))[moved].mean()), 3)}


if __name__ == "__main__":
    db = duckdb.connect(str(HERE / "data" / "market.duckdb"), read_only=True)
    table = db.sql("SELECT * FROM features ORDER BY day, step").df()
    X = list(FEATURES)
    learn, check = table[table.day < TRAIN_DAYS], table[table.day >= TRAIN_DAYS]

    models = {
        "linear": make_pipeline(StandardScaler(), Ridge(10)),
        "boosted trees": make_pipeline(StandardScaler(), HistGradientBoostingRegressor(
            max_iter=150, learning_rate=0.06, max_leaf_nodes=15, min_samples_leaf=300, random_state=0)),
        "neural network": make_pipeline(StandardScaler(), MLPRegressor(
            hidden_layer_sizes=(16,), alpha=0.01, early_stopping=True, max_iter=60, random_state=0)),
    }
    results = {}
    for name, model in models.items():
        model.fit(learn[X], learn.target)
        results[name] = score(model.predict(check[X]), check.target.to_numpy())
        print(f"{name:15s} {results[name]}")
    rule = score(np.sign(check.flow_50), check.target.to_numpy())
    print(f"{'simple rule':15s} {rule}   (follow whoever was in a hurry)")

    # A more complicated model has to be clearly better to be worth it.
    best = max(results, key=lambda k: results[k]["correlation"])
    print("best:", best, "| kept: linear" if results[best]["correlation"] - results["linear"]["correlation"] < 0.01
          else "| WARNING: clearly better than linear, change the bot")

    scale, ridge = models["linear"][0], models["linear"][-1]
    weights = ridge.coef_ / scale.scale_
    (HERE / "outputs").mkdir(exist_ok=True)
    (HERE / "outputs" / "model.json").write_text(json.dumps({
        "features": X, "weights": weights.tolist(), "bias": float(ridge.intercept_ - weights @ scale.mean_),
        "importance": dict(zip(X, np.round(ridge.coef_, 3).tolist())),
        "models": results, "simple_rule": rule}, indent=1))
