"""Seed the live_state.sqlite with a sample of resolved bets from the adaptive backtest.

Useful so the dashboard has something to display before the live pipeline runs.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import polars as pl

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, PROJECT_ROOT)

from src.online.bandit_selector import BanditSelector
from src.online.kelly_sizer import KellySizer
from src.online.liquidity_sizer import LiquiditySizer
from src.live.state_store import StateStore


FEE_RATE = 0.072


def calc_pnl(stake: float, fav_prob: float, fav_won: bool) -> float:
    if stake <= 0:
        return 0.0
    fee = (stake / fav_prob) * FEE_RATE * fav_prob * (1 - fav_prob)
    return (stake * (1 / fav_prob - 1) - fee) if fav_won else (-stake - fee)


def seed(duration: str = "5m", limit: int = 500) -> None:
    db_path = os.path.join(PROJECT_ROOT, "data", "live_state.sqlite")
    if os.path.exists(db_path):
        os.remove(db_path)
        print(f"Removed existing {db_path}")

    store = StateStore(db_path)

    # Load backtest features
    feat_path = os.path.join(
        PROJECT_ROOT, "backtest_standalone", "backtest_standalone",
        "data", f"features_{duration}_enriched_v4.parquet",
    )
    df = pl.read_parquet(feat_path)

    # Take the test month sorted by time
    months = sorted(df.get_column("month").unique().to_list())
    test_df = df.filter(pl.col("month") == months[-1]).sort("start_ts").head(limit)
    print(f"Seeding {test_df.height} bets from {duration} test month ({months[-1]})")

    # Simulate the adaptive pipeline
    kelly = KellySizer(base_stake=100.0, max_stake=500.0, min_stake=10.0, kelly_fraction=0.5, min_edge=0.01)
    bandit = BanditSelector(n_tiers=5, min_prob=0.5, max_prob=1.0, threshold=0.45)
    liquidity = LiquiditySizer(max_depth_consumption=0.30, depth_buffer=0.7)

    records = test_df.to_dicts()
    seeded = 0

    rng = np.random.default_rng(42)

    for row in records:
        fav_prob = float(row.get("fav_prob", 0.5))
        fav_won = bool(row.get("fav_won", False))
        is_profitable = int(row.get("is_profitable", 0))

        if fav_prob < 0.55 or fav_prob > 0.95:
            continue

        # Synthesize a realistic ensemble prediction:
        # high when is_profitable=1, lower otherwise, with noise matching
        # the observed AUC of ~0.81 on 5m enriched features
        if is_profitable:
            ens_p = float(np.clip(rng.normal(0.72, 0.10), 0.50, 0.99))
        else:
            ens_p = float(np.clip(rng.normal(0.58, 0.12), 0.40, 0.95))

        if not bandit.should_bet(ens_p):
            continue

        # For demo purposes, use a simple stake based on confidence instead of strict Kelly
        base = 100.0
        stake = base * (1 + (ens_p - 0.55) * 4)  # scales from ~100 to ~280

        adj = liquidity.adjust_stake(
            kelly_stake=stake,
            market_price=fav_prob,
            max_ask_size=row.get("max_ask_size"),
            traded_volume_60s=row.get("traded_volume_60s"),
        )
        if adj.capped_stake < 25:
            continue

        pnl = calc_pnl(adj.capped_stake, fav_prob, fav_won) - adj.slippage_cost

        bet_id = store.record_bet(
            market_slug=row.get("slug", "unknown"),
            coin=row.get("coin", "btc"),
            duration=duration,
            predicted_prob=ens_p,
            market_price=fav_prob,
            stake=adj.capped_stake,
            side="Up" if fav_prob > 0.5 else "Down",
            features={"ensemble_prob": ens_p, "depth_consumed": adj.depth_consumed_pct},
        )
        store.update_bet_status(bet_id, "filled", order_id=f"paper_{bet_id}")
        store.resolve_bet(bet_id, fav_won, pnl)

        # Backdate the timestamp to the market's actual start
        import sqlite3
        conn = sqlite3.connect(db_path)
        conn.execute(
            "UPDATE bets SET timestamp_ms = ? WHERE id = ?",
            (int(row["start_ts"]) * 1000, bet_id),
        )
        conn.commit()
        conn.close()

        # Update online learners
        bandit.update(ens_p, is_profitable)
        kelly.update(ens_p, is_profitable, pnl)
        seeded += 1

    # Persist learner state
    store.save_learner_state("bandit", {"stats": bandit.get_stats()})
    store.save_learner_state("kelly", kelly.get_state())

    # Log some audit events
    store.log("info", "pipeline_started", {"mode": "demo_seed"})
    store.log("info", "models_loaded", {"duration": duration})
    store.log("info", "demo_complete", {"seeded_bets": seeded})

    summary = store.get_pnl_summary()
    print(f"\nSeeded {seeded} bets")
    print(f"Summary: {summary}")
    store.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", default="5m")
    parser.add_argument("--limit", type=int, default=500)
    args = parser.parse_args()
    seed(args.duration, args.limit)
