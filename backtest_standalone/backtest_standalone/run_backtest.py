#!/usr/bin/env python3
"""
Standalone backtest for Polymarket crypto up/down dual-model tiered strategy.

Two modes:
  1. Pre-built features (fast): uses cached data/features_5m.parquet
  2. From raw data (--from-raw): rebuilds features from raw trade/quote parquets

Supports both 5m and 15m durations.

Usage:
    python3 run_backtest.py                                        # 5m, cached features
    python3 run_backtest.py --duration 15m --from-raw              # 15m, rebuild from raw
    python3 run_backtest.py --std-stake 37.50 --high-stake 75.00   # production stakes
    python3 run_backtest.py --coins btc eth sol                    # subset of coins
"""

import argparse
import json
import os
import warnings
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
import polars as pl
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from config import COINS, CRYPTO_FEE_RATE, DATA_DIR, FEATURE_COLS, RESULTS_DIR, DURATION_CONFIG
from evaluate import compute_ece, evaluate

warnings.filterwarnings("ignore")


# ── Helpers ──────────────────────────────────────────────────────────────────

def get_feature_matrix(df, feature_cols=None):
    """Get X matrix, filling NaNs with median."""
    cols = feature_cols or FEATURE_COLS
    available = [c for c in cols if c in df.columns]
    X = df.select(available)
    exprs = []
    for col in available:
        col_s = X.get_column(col)
        has_null = col_s.null_count() > 0
        has_nan = False
        if col_s.dtype in [pl.Float32, pl.Float64]:
            has_nan = col_s.is_nan().any()
            
        if has_null or has_nan:
            valid_series = col_s.filter(~col_s.is_null())
            if valid_series.dtype in [pl.Float32, pl.Float64]:
                valid_series = valid_series.filter(~valid_series.is_nan())
            if len(valid_series) > 0:
                median_val = valid_series.median()
            else:
                median_val = 0.0
                
            condition = pl.col(col).is_null()
            if col_s.dtype in [pl.Float32, pl.Float64]:
                condition = condition | pl.col(col).is_nan()
            
            exprs.append(
                pl.when(condition)
                .then(pl.lit(median_val))
                .otherwise(pl.col(col))
                .alias(col)
            )
    if exprs:
        X = X.with_columns(exprs)
    return X, available


def _build_logistic_pipeline(c_value, penalty="l2"):
    kwargs = {
        "C": c_value,
        "max_iter": 3000,
        "random_state": 42,
    }
    if penalty == "l1":
        kwargs["penalty"] = "l1"
        kwargs["solver"] = "liblinear"
    else:
        kwargs["penalty"] = "l2"
    return Pipeline([
        ("scaler", StandardScaler()),
        ("lr", LogisticRegression(**kwargs)),
    ])


def _top20_roi(df, probs):
    tmp = df.with_columns(pl.Series("_pred", probs))
    k = max(1, int(len(tmp) * 0.2))
    top = tmp.top_k(k, by="_pred")
    return float(top.get_column("pnl").sum() / (len(top) * 100) * 100)


# ── Model selection ──────────────────────────────────────────────────────────

def select_logistic_model(train):
    """Pick the logistic config using ordered time splits."""
    X_train, used_cols = get_feature_matrix(train)
    y_train = train.get_column("is_profitable").to_numpy()

    candidates = [
        {"name": "logreg_l2_c1.0", "c": 1.0, "penalty": "l2"},
        {"name": "logreg_l2_c0.3", "c": 0.3, "penalty": "l2"},
        {"name": "logreg_l1_c0.20", "c": 0.20, "penalty": "l1"},
        {"name": "logreg_l1_c0.10", "c": 0.10, "penalty": "l1"},
        {"name": "logreg_l1_c0.05", "c": 0.05, "penalty": "l1"},
    ]

    n_splits = min(4, len(train) // 3000)
    if n_splits < 2:
        fallback = candidates[0]
        model = _build_logistic_pipeline(fallback["c"], fallback["penalty"])
        model.fit(X_train.to_pandas(), y_train)
        return fallback["name"], model

    splitter = TimeSeriesSplit(n_splits=n_splits)
    results = []

    X_train_pd = X_train.to_pandas()

    for candidate in candidates:
        fold_metrics = []
        for train_idx, val_idx in splitter.split(X_train_pd):
            fitted = _build_logistic_pipeline(candidate["c"], candidate["penalty"])
            fitted.fit(X_train_pd.iloc[train_idx], y_train[train_idx])
            probs = fitted.predict_proba(X_train_pd.iloc[val_idx])[:, 1]
            y_val = y_train[val_idx]
            fold_metrics.append({
                "auc": float(roc_auc_score(y_val, probs)),
                "brier": float(brier_score_loss(y_val, probs)),
                "ece": float(compute_ece(y_val, probs)),
                "top20_roi": float(_top20_roi(train[val_idx], probs)),
            })

        results.append({
            "name": candidate["name"],
            "c": candidate["c"],
            "penalty": candidate["penalty"],
            "mean_auc": float(np.mean([m["auc"] for m in fold_metrics])),
            "mean_top20_roi": float(np.mean([m["top20_roi"] for m in fold_metrics])),
            "mean_ece": float(np.mean([m["ece"] for m in fold_metrics])),
            "mean_brier": float(np.mean([m["brier"] for m in fold_metrics])),
        })

    best = max(results, key=lambda x: (x["mean_auc"], x["mean_top20_roi"], -x["mean_ece"], -x["mean_brier"]))
    model = _build_logistic_pipeline(best["c"], best["penalty"])
    model.fit(X_train_pd, y_train)

    print(f"\n  Logistic model selection:")
    for r in results:
        marker = " <--" if r["name"] == best["name"] else ""
        print(f"    {r['name']}: cv_auc={r['mean_auc']:.4f}, cv_top20={r['mean_top20_roi']:+.2f}%, cv_ece={r['mean_ece']:.4f}{marker}")

    return best["name"], model


# ── Main backtest ────────────────────────────────────────────────────────────

def run_backtest(
    duration="5m",
    std_stake=100.0,
    high_stake=200.0,
    coins=None,
    train_months=None,
    test_months=None,
    features_path=None,
    from_raw=False,
    entry_secs=None,
):
    coins = coins or COINS
    dcfg = DURATION_CONFIG[duration]
    train_months = train_months or dcfg["train_months"]
    test_months = test_months or dcfg["test_months"]

    # Load or build features
    if from_raw:
        from build_features import build_features
        all_months = list(dict.fromkeys(train_months + test_months))
        df = build_features(duration, coins=coins, months=all_months, entry_secs=entry_secs)
    else:
        if features_path is None:
            features_path = os.path.join(DATA_DIR, f"features_{duration}.parquet")
        df = pl.read_parquet(features_path)
        print(f"Loaded {len(df):,} markets from {features_path}")

    # Filter coins
    df = df.filter(pl.col("coin").is_in(coins))

    # Split
    train = df.filter(pl.col("month").is_in(train_months))
    test = df.filter(pl.col("month").is_in(test_months))
    if len(train) == 0 or len(test) == 0:
        raise ValueError(f"Empty split. Train months {train_months} -> {len(train)} rows, "
                         f"Test months {test_months} -> {len(test)} rows. "
                         f"Available months: {sorted(df.get_column('month').unique().to_list())}")

    X_train, used_cols = get_feature_matrix(train)
    X_test, _ = get_feature_matrix(test)
    y_train = train.get_column("is_profitable").to_numpy()

    print(f"\n{'='*70}")
    print(f"  POLYMARKET CRYPTO UP/DOWN BACKTEST — {duration.upper()}")
    print(f"{'='*70}")
    print(f"  Train: {', '.join(train_months)} ({len(train):,} markets)")
    print(f"  Test:  {', '.join(test_months)} ({len(test):,} markets)")
    print(f"  Coins: {', '.join(coins)}")
    print(f"  Features: {len(used_cols)}")
    print(f"  Stakes: ${std_stake} standard / ${high_stake} high conviction")
    print(f"  Train profitable: {y_train.mean():.1%}, Test profitable: {test.get_column('is_profitable').mean():.1%}")

    # ── Train LogReg ─────────────────────────────────────────────────────
    lr_name, lr = select_logistic_model(train)
    test = test.with_columns(pl.Series("lr_pred", lr.predict_proba(X_test.to_pandas())[:, 1]))
    lr_metrics = evaluate(test.to_pandas(), pred_col="lr_pred", label=f"LogReg — {duration} OOS")

    # ── Train GBT ────────────────────────────────────────────────────────
    gbt = GradientBoostingClassifier(
        n_estimators=400, max_depth=4, learning_rate=0.05,
        min_samples_leaf=50, subsample=0.8, random_state=42,
    )
    gbt.fit(X_train.to_pandas(), y_train)
    test = test.with_columns(pl.Series("gbt_pred", gbt.predict_proba(X_test.to_pandas())[:, 1]))
    gbt_metrics = evaluate(test.to_pandas(), pred_col="gbt_pred", label=f"GBT Profitability — {duration} OOS")

    # Feature importances
    importances = pd.Series(gbt.feature_importances_, index=used_cols).sort_values(ascending=False)
    print(f"\n  GBT top 10 features:")
    for feat, imp in importances.head(10).items():
        print(f"    {feat:>25s}: {imp:.4f}")

    # ── Dual-model thresholds (from training data) ───────────────────────
    train = train.with_columns([
        pl.Series("lr_pred", lr.predict_proba(X_train.to_pandas())[:, 1]),
        pl.Series("gbt_pred", gbt.predict_proba(X_train.to_pandas())[:, 1])
    ])

    gbt_t60 = train.get_column("gbt_pred").quantile(0.40)
    lr_t75_cond = train.filter(pl.col("gbt_pred") >= gbt_t60).get_column("lr_pred").quantile(0.25)
    lr_t40 = train.get_column("lr_pred").quantile(0.60)
    gbt_t60_cond = train.filter(pl.col("lr_pred") >= lr_t40).get_column("gbt_pred").quantile(0.40)

    print(f"\n{'='*70}")
    print(f"  DUAL-MODEL TIERED STRATEGY — {duration.upper()}")
    print(f"{'='*70}")
    print(f"  Standard: GBT >= {gbt_t60:.4f}, then LR >= {lr_t75_cond:.4f}")
    print(f"  High conv: LR >= {lr_t40:.4f}, then GBT >= {gbt_t60_cond:.4f}")

    std_mask_expr = (pl.col("gbt_pred") >= gbt_t60) & (pl.col("lr_pred") >= lr_t75_cond)
    high_mask_expr = (pl.col("lr_pred") >= lr_t40) & (pl.col("gbt_pred") >= gbt_t60_cond)

    std_mask_s = test.select(std_mask_expr.alias("mask")).get_column("mask")
    high_mask_s = test.select(high_mask_expr.alias("mask")).get_column("mask")

    std_only = std_mask_s & ~high_mask_s
    both = std_mask_s & high_mask_s

    print(f"\n  Test tier distribution:")
    print(f"    Standard only: {std_only.sum():,}")
    print(f"    Both (std+high): {both.sum():,}")
    print(f"    Skip: {(~std_mask_s).sum():,}")

    # ── Simulate PnL ─────────────────────────────────────────────────────
    all_bets = test.filter(std_mask_s)
    all_bets = all_bets.with_columns(
        pl.when(high_mask_expr).then(pl.lit(high_stake)).otherwise(pl.lit(std_stake)).alias("stake")
    )

    all_bets = all_bets.with_columns(
        ((pl.col("stake") / pl.col("fav_prob")) * CRYPTO_FEE_RATE * pl.col("fav_prob") * (1 - pl.col("fav_prob"))).alias("fee")
    )
    all_bets = all_bets.with_columns(
        pl.when(pl.col("fav_won"))
        .then(pl.col("stake") * (1 / pl.col("fav_prob") - 1) - pl.col("fee"))
        .otherwise(-pl.col("stake") - pl.col("fee"))
        .alias("tiered_pnl")
    )

    tiered_pnl = all_bets.get_column("tiered_pnl").sum()
    tiered_wagered = all_bets.get_column("stake").sum()
    tiered_roi = tiered_pnl / tiered_wagered * 100 if tiered_wagered > 0 else 0.0

    # Baseline
    base = test.filter((pl.col("fav_prob") >= 0.65) & (pl.col("fav_prob") <= 0.90))
    base_pnl = base.get_column("pnl").sum()
    base_roi = base_pnl / (len(base) * 100) * 100 if len(base) > 0 else 0

    weekly_df = all_bets.group_by("year_week").agg(pl.col("tiered_pnl").sum()).sort("year_week")
    weekly_pnl = weekly_df.get_column("tiered_pnl")
    pos_wk = (weekly_pnl > 0).sum()
    worst_week = weekly_pnl.min() if len(weekly_pnl) else 0.0

    print(f"\n  Baseline (65-90%, $100): {len(base):5d} bets, ROI={base_roi:+.1f}%, P&L=${base_pnl:+,.0f}")
    print(f"  Tiered (${std_stake}/${high_stake}):  {len(all_bets):5d} bets, ROI={tiered_roi:+.1f}%, P&L=${tiered_pnl:+,.0f}")
    print(f"  Weeks: {pos_wk}/{len(weekly_pnl)} positive, worst=${worst_week:+,.0f}")

    print(f"\n  Per coin:")
    for coin in sorted(all_bets.get_column("coin").unique().to_list()):
        c = all_bets.filter(pl.col("coin") == coin)
        cpnl = c.get_column("tiered_pnl").sum()
        cstake = c.get_column("stake").sum()
        croi = cpnl / cstake * 100 if cstake > 0 else 0.0
        n_high = (c.get_column("stake") == high_stake).sum()
        print(f"    {coin.upper()}: {len(c):4d} bets ({n_high} high), ROI={croi:+.1f}%, P&L=${cpnl:+,.0f}")

    print(f"\n  Weekly:")
    for row in weekly_df.iter_rows(named=True):
        print(f"    {row['year_week']}: ${row['tiered_pnl']:+,.0f}")

    # ── Save artifacts ───────────────────────────────────────────────────
    joblib.dump(lr, os.path.join(RESULTS_DIR, f"logistic_{duration}.pkl"))
    joblib.dump(gbt, os.path.join(RESULTS_DIR, f"gbt_profitability_{duration}.pkl"))
    joblib.dump({
        "gbt_t60": float(gbt_t60),
        "lr_t75_cond": float(lr_t75_cond),
        "lr_t40": float(lr_t40),
        "gbt_t60_cond": float(gbt_t60_cond),
    }, os.path.join(RESULTS_DIR, f"thresholds_{duration}.pkl"))

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "duration": duration,
        "config": {
            "train_months": train_months,
            "test_months": test_months,
            "coins": coins,
            "std_stake": std_stake,
            "high_stake": high_stake,
            "feature_count": len(used_cols),
        },
        "dataset": {
            "train_rows": int(len(train)),
            "test_rows": int(len(test)),
        },
        "logistic": {
            "name": lr_name,
            **lr_metrics,
        },
        "gbt": gbt_metrics,
        "dual_model": {
            "thresholds": {
                "gbt_t60": float(gbt_t60),
                "lr_t75_cond": float(lr_t75_cond),
                "lr_t40": float(lr_t40),
                "gbt_t60_cond": float(gbt_t60_cond),
            },
            "bets": int(len(all_bets)),
            "high_bets": int((all_bets.get_column("stake") == high_stake).sum()),
            "roi": float(tiered_roi),
            "pnl": float(tiered_pnl),
            "baseline_bets": int(len(base)),
            "baseline_roi": float(base_roi),
            "baseline_pnl": float(base_pnl),
            "positive_weeks": int(pos_wk),
            "total_weeks": int(len(weekly_pnl)),
            "worst_week": float(worst_week),
        },
    }

    summary_path = os.path.join(RESULTS_DIR, f"backtest_summary_{duration}.json")
    with open(summary_path, "w") as f:
        json.dump(summary, f, indent=2)

    print(f"\n  Models saved to {RESULTS_DIR}/")
    print(f"  Summary saved to {summary_path}")
    print(f"\n{'='*70}")
    print(f"  DONE — {duration.upper()}")
    print(f"{'='*70}")

    return summary


def main():
    parser = argparse.ArgumentParser(description="Standalone backtest for crypto up/down dual-model strategy")
    parser.add_argument("--duration", default="5m", choices=["5m", "15m"], help="Market duration")
    parser.add_argument("--std-stake", type=float, default=100.0, help="Standard tier stake (default: $100)")
    parser.add_argument("--high-stake", type=float, default=200.0, help="High conviction tier stake (default: $200)")
    parser.add_argument("--coins", nargs="+", default=COINS, help="Coins to include")
    parser.add_argument("--train-months", nargs="+", help="Training months (default: from duration config)")
    parser.add_argument("--test-months", nargs="+", help="Test months (default: from duration config)")
    parser.add_argument("--features", help="Path to features parquet (overrides default)")
    parser.add_argument("--from-raw", action="store_true", help="Rebuild features from raw trade/quote parquets")
    parser.add_argument("--entry-secs", type=int, help="Override entry window in seconds (with --from-raw)")
    args = parser.parse_args()

    run_backtest(
        duration=args.duration,
        std_stake=args.std_stake,
        high_stake=args.high_stake,
        coins=args.coins,
        train_months=args.train_months,
        test_months=args.test_months,
        features_path=args.features,
        from_raw=args.from_raw,
        entry_secs=args.entry_secs,
    )


if __name__ == "__main__":
    main()
