"""3-layer adaptive pipeline: XGBoost prediction → bandit selection → Kelly sizing.

Processes markets chronologically, learning from each outcome.
Integrates drift detection to trigger model retrains.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import polars as pl
import xgboost as xgb
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, PROJECT_ROOT)

from src.online.bandit_selector import BanditSelector
from src.online.drift_detector import DriftDetector
from src.online.kelly_sizer import KellySizer
from src.online.rolling_retrain import RetrainScheduler


FEE_RATE = 0.072

FEATURE_COLS = [
    "early_vol", "log_early_vol", "early_trades", "fav_prob", "buy_frac",
    "avg_trade_size", "max_trade_size", "size_entropy",
    "vol_decel", "trade_decel", "prev_1_vol", "prev_2_vol", "avg5_vol",
    "hour_sin", "hour_cos", "size_cv", "max_trade_pct", "abs_imbalance",
    "price_range", "mean_itt", "max_itt", "itt_cv",
    "vol_q0", "vol_q1", "vol_q2", "vol_q3",
    "trades_q0", "trades_q1", "trades_q2", "trades_q3",
    "mean_spread", "spread_widening", "spread_at_60",
    "ask_depth_60", "bid_depth_60", "mean_ask_depth",
    "quote_count", "quote_rate_decel", "cross_coin_early",
    "prev_1_early_vol", "prev_2_early_vol",
    "ofi_60", "macd_5_13", "macd_signal", "macd_hist",
    "rsi_5", "micro_price", "dist_to_vwap", "decayed_ofi",
]

XGB_PARAMS = {
    "n_estimators": 400, "max_depth": 4, "learning_rate": 0.05,
    "min_child_weight": 50, "subsample": 0.8, "colsample_bytree": 0.8,
    "objective": "binary:logistic", "eval_metric": "logloss",
    "random_state": 42, "n_jobs": -1, "verbosity": 0,
}


@dataclass
class BetRecord:
    market_idx: int
    slug: str
    coin: str
    predicted_prob: float
    market_price: float
    stake: float
    fav_won: bool
    pnl: float
    bandit_approved: bool
    kelly_stake: float


def _calc_pnl(stake: float, fav_prob: float, fav_won: bool) -> float:
    if stake <= 0:
        return 0.0
    fee = (stake / fav_prob) * FEE_RATE * fav_prob * (1 - fav_prob)
    return (stake * (1 / fav_prob - 1) - fee) if fav_won else (-stake - fee)


def _prepare_row_features(row: dict, feature_cols: list[str]) -> np.ndarray:
    vals = []
    for c in feature_cols:
        v = row.get(c, 0.0)
        if v is None or (isinstance(v, float) and np.isnan(v)):
            v = 0.0
        vals.append(float(v))
    return np.array(vals).reshape(1, -1)


def run_adaptive_backtest(
    duration: str = "15m",
    kelly_fraction: float = 0.25,
    bandit_threshold: float = 0.52,
    retrain_every: int = 500,
) -> dict[str, Any]:
    """Run full 3-layer adaptive backtest."""
    data_dir = os.path.join(PROJECT_ROOT, "backtest_standalone", "backtest_standalone", "data")
    df = pl.read_parquet(os.path.join(data_dir, f"features_{duration}.parquet"))

    months = sorted(df.get_column("month").unique().to_list())
    train_months = months[:-1]
    test_month = months[-1]

    train_df = df.filter(pl.col("month").is_in(train_months))
    test_df = df.filter(pl.col("month") == test_month).sort("start_ts")

    print(f"\n{'='*70}")
    print(f"  ADAPTIVE PIPELINE — {duration.upper()}")
    print(f"{'='*70}")
    print(f"  Train: {', '.join(train_months)} ({train_df.height:,} markets)")
    print(f"  Test:  {test_month} ({test_df.height:,} markets, processed chronologically)")

    # -- Initial model training --
    available = [c for c in FEATURE_COLS if c in train_df.columns]
    X_train = train_df.select(available).fill_null(0.0).to_numpy().astype(np.float64)
    y_train = train_df.get_column("is_profitable").to_numpy().astype(np.float64)

    # LogReg (static — not retrained)
    lr = Pipeline([("scaler", StandardScaler()), ("lr", LogisticRegression(C=0.3, max_iter=3000, random_state=42))])
    lr.fit(X_train, y_train)

    # XGBoost (retrained on drift)
    xgb_model = xgb.XGBClassifier(**XGB_PARAMS)
    xgb_model.fit(X_train, y_train)

    # Compute dual-model thresholds from training data
    lr_train_p = lr.predict_proba(X_train)[:, 1]
    xgb_train_p = xgb_model.predict_proba(X_train)[:, 1]
    xgb_t60 = np.percentile(xgb_train_p, 40)
    lr_t75_cond = np.percentile(lr_train_p[xgb_train_p >= xgb_t60], 25)

    # -- Initialize online components --
    kelly = KellySizer(
        base_stake=100.0, max_stake=500.0, min_stake=25.0,
        kelly_fraction=kelly_fraction,
    )
    bandit = BanditSelector(
        n_tiers=5, min_prob=0.5, max_prob=1.0,
        threshold=bandit_threshold,
    )
    drift = DriftDetector(min_instances=50, delta=0.005, threshold=50)

    # Rolling retrain
    retrainer = RetrainScheduler(
        feature_cols=FEATURE_COLS, model_params=XGB_PARAMS,
        retrain_every=retrain_every,
    )
    retrainer.initialize(train_df)

    # -- Process test data chronologically --
    test_records = test_df.to_dicts()

    bets_adaptive: list[BetRecord] = []
    bets_fixed: list[BetRecord] = []  # baseline: fixed threshold + fixed stake
    drift_events = 0

    for i, row in enumerate(test_records):
        X_row = _prepare_row_features(row, available)

        lr_p = float(lr.predict_proba(X_row)[:, 1][0])
        xgb_p = float(retrainer.model.predict_proba(X_row)[:, 1][0])

        # Dual-model gate
        passes_gate = (xgb_p >= xgb_t60) and (lr_p >= lr_t75_cond)
        ensemble_prob = (lr_p + xgb_p) / 2
        market_price = float(row.get("fav_prob", 0.5))
        fav_won = bool(row.get("fav_won", False))
        is_profitable = int(row.get("is_profitable", 0))

        # --- Fixed baseline ---
        if passes_gate:
            f_pnl = _calc_pnl(100.0, market_price, fav_won)
            bets_fixed.append(BetRecord(
                market_idx=i, slug=row.get("slug", ""), coin=row.get("coin", ""),
                predicted_prob=ensemble_prob, market_price=market_price,
                stake=100.0, fav_won=fav_won, pnl=f_pnl,
                bandit_approved=True, kelly_stake=100.0,
            ))

        # --- Adaptive pipeline ---
        if passes_gate:
            # Layer 2: Bandit decides whether to bet
            bandit_approved = bandit.should_bet(ensemble_prob)

            # Layer 3: Kelly sizes the bet
            kelly_stake = kelly.compute_kelly_stake(ensemble_prob, market_price)

            if bandit_approved and kelly_stake > 0:
                a_pnl = _calc_pnl(kelly_stake, market_price, fav_won)
                bets_adaptive.append(BetRecord(
                    market_idx=i, slug=row.get("slug", ""), coin=row.get("coin", ""),
                    predicted_prob=ensemble_prob, market_price=market_price,
                    stake=kelly_stake, fav_won=fav_won, pnl=a_pnl,
                    bandit_approved=True, kelly_stake=kelly_stake,
                ))

            # Update all online components
            bandit.update(ensemble_prob, is_profitable)
            kelly.update(ensemble_prob, is_profitable, _calc_pnl(100.0, market_price, fav_won))

        # Drift detection (on all markets, not just bets)
        if passes_gate:
            is_error = 1 - is_profitable
            if drift.update(is_error):
                drift_events += 1
                retrainer.force_retrain(f"drift #{drift_events}")

        # Rolling retrain buffer
        retrainer.add_outcome(row)

    # -- Results --
    a_total_pnl = sum(b.pnl for b in bets_adaptive)
    a_wagered = sum(b.stake for b in bets_adaptive)
    a_roi = a_total_pnl / a_wagered * 100 if a_wagered > 0 else 0

    f_total_pnl = sum(b.pnl for b in bets_fixed)
    f_wagered = sum(b.stake for b in bets_fixed)
    f_roi = f_total_pnl / f_wagered * 100 if f_wagered > 0 else 0

    print(f"\n  Fixed baseline:  {len(bets_fixed):,} bets, "
          f"P&L=${f_total_pnl:+,.0f}, ROI={f_roi:+.1f}%")
    print(f"  Adaptive:        {len(bets_adaptive):,} bets, "
          f"P&L=${a_total_pnl:+,.0f}, ROI={a_roi:+.1f}%")

    if bets_adaptive:
        avg_stake = np.mean([b.stake for b in bets_adaptive])
        print(f"  Avg adaptive stake: ${avg_stake:.0f}")

    print(f"  Drift events: {drift_events}")
    print(f"  Retrains: {retrainer.get_state()['retrain_count']}")
    print(f"  Kelly state: {kelly.get_state()}")

    print(f"\n  Bandit tier stats:")
    for s in bandit.get_stats():
        print(f"    {s['range']}: {s['trials']:,} trials, "
              f"WR={s['win_rate']:.3f}, alpha={s['alpha']:.0f}, beta={s['beta']:.0f}")

    return {
        "duration": duration,
        "fixed": {"bets": len(bets_fixed), "pnl": f_total_pnl, "roi": f_roi},
        "adaptive": {"bets": len(bets_adaptive), "pnl": a_total_pnl, "roi": a_roi},
        "drift_events": drift_events,
        "retrains": retrainer.get_state()["retrain_count"],
        "bandit_stats": bandit.get_stats(),
        "kelly_state": kelly.get_state(),
    }


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", default="15m", choices=["5m", "15m"])
    parser.add_argument("--kelly-fraction", type=float, default=0.25)
    parser.add_argument("--bandit-threshold", type=float, default=0.52)
    parser.add_argument("--retrain-every", type=int, default=500)
    args = parser.parse_args()

    run_adaptive_backtest(
        duration=args.duration,
        kelly_fraction=args.kelly_fraction,
        bandit_threshold=args.bandit_threshold,
        retrain_every=args.retrain_every,
    )
