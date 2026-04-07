"""Train and export the final XGBoost + LR models for live use.

Trains on the full enriched feature set (Binance + cross-coin + depth)
and saves to data/models/ for the paper trader to load.
"""

from __future__ import annotations

import json
import os
import sys

import joblib
import numpy as np
import polars as pl
import xgboost as xgb
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, PROJECT_ROOT)

from src.live.live_features import FEATURE_COLS

XGB_PARAMS = {
    "n_estimators": 600, "max_depth": 6, "learning_rate": 0.03,
    "min_child_weight": 30, "subsample": 0.8, "colsample_bytree": 0.8,
    "objective": "binary:logistic", "eval_metric": "logloss",
    "random_state": 42, "n_jobs": -1, "verbosity": 0,
}


def export(duration: str = "5m") -> None:
    feat_path = os.path.join(
        PROJECT_ROOT, "backtest_standalone", "backtest_standalone",
        "data", f"features_{duration}_enriched_v4.parquet",
    )
    df = pl.read_parquet(feat_path)
    print(f"Loaded {df.height:,} markets from {feat_path}")

    # Use ALL months for the final model (we're going live, no test set)
    available = [c for c in FEATURE_COLS if c in df.columns]
    print(f"Features: {len(available)}/{len(FEATURE_COLS)} available")

    X = df.select(available).fill_null(0.0).to_numpy().astype(np.float64)
    y = df.get_column("is_profitable").to_numpy().astype(np.float64)

    print(f"Training set: {X.shape}, profitable rate: {y.mean():.3f}")

    # LogReg
    lr = Pipeline([
        ("scaler", StandardScaler()),
        ("lr", LogisticRegression(C=0.3, max_iter=3000, random_state=42)),
    ])
    lr.fit(X, y)
    print("LR trained")

    # XGBoost
    xm = xgb.XGBClassifier(**XGB_PARAMS)
    xm.fit(X, y)
    print("XGBoost trained")

    # Save
    out_dir = os.path.join(PROJECT_ROOT, "data", "models")
    os.makedirs(out_dir, exist_ok=True)

    lr_path = os.path.join(out_dir, f"lr_{duration}.pkl")
    joblib.dump(lr, lr_path)
    print(f"Saved LR to {lr_path}")

    xgb_path = os.path.join(out_dir, f"xgb_{duration}.json")
    xm.save_model(xgb_path)
    print(f"Saved XGBoost to {xgb_path}")

    # Save feature column list for the loader
    feat_list_path = os.path.join(out_dir, f"feature_cols_{duration}.json")
    with open(feat_list_path, "w") as f:
        json.dump({"feature_cols": available}, f, indent=2)
    print(f"Saved feature list to {feat_list_path}")

    # Compute and save thresholds (for dual-model gating)
    lr_train_p = lr.predict_proba(X)[:, 1]
    xgb_train_p = xm.predict_proba(X)[:, 1]
    xgb_t60 = float(np.percentile(xgb_train_p, 40))
    lr_t75_cond = float(np.percentile(lr_train_p[xgb_train_p >= xgb_t60], 25))

    thresh_path = os.path.join(out_dir, f"thresholds_{duration}.json")
    with open(thresh_path, "w") as f:
        json.dump({"xgb_t60": xgb_t60, "lr_t75_cond": lr_t75_cond}, f, indent=2)
    print(f"Saved thresholds to {thresh_path}: {xgb_t60=:.4f} {lr_t75_cond=:.4f}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", default="5m", choices=["5m", "15m"])
    args = parser.parse_args()
    export(args.duration)
