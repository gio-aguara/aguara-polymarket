"""Extract realistic depth estimates from raw quote files.

Computes per-market:
- max_ask_size: largest single ask snapshot
- max_bid_size: largest single bid snapshot
- sum_unique_ask_states: sum of distinct (ask_price, ask_size) combinations
  (proxy for total ask liquidity that flowed through during the entry window)
- sum_unique_bid_states: same for bids
- ask_states_count: number of unique ask states
- traded_volume_60s: total trade volume in entry window (proven hittable)
"""

from __future__ import annotations

import os
from multiprocessing import Pool

import polars as pl


DATA_DIR = os.path.join(
    os.path.dirname(__file__), "..", "..",
    "backtest_standalone", "backtest_standalone", "data"
)
RAW_DIR = os.path.join(DATA_DIR, "raw")
MONTHS = ["2025-12", "2026-01", "2026-02", "2026-03"]


def _find_path(slug: str, kind: str) -> str | None:
    for m in MONTHS:
        p = os.path.join(RAW_DIR, m, kind, f"{slug}_Up.parquet")
        if os.path.exists(p):
            return p
    return None


def _extract_for_market(args: tuple[str, int]) -> dict:
    slug, start_ts = args
    out = {
        "slug": slug,
        "max_ask_size": None,
        "max_bid_size": None,
        "sum_unique_ask_states": None,
        "sum_unique_bid_states": None,
        "ask_states_count": None,
        "traded_volume_60s": None,
    }

    market_start_us = start_ts * 1_000_000

    # Quote-based depth
    qpath = _find_path(slug, "quotes")
    if qpath is not None:
        try:
            df = pl.read_parquet(qpath)
            df = df.with_columns([
                pl.col("bid_price").cast(pl.Float64, strict=False),
                pl.col("bid_size").cast(pl.Float64, strict=False),
                pl.col("ask_price").cast(pl.Float64, strict=False),
                pl.col("ask_size").cast(pl.Float64, strict=False),
                ((pl.col("timestamp_us") - market_start_us) / 1e6).alias("t_seconds"),
            ])
            early = df.filter((pl.col("t_seconds") >= 0) & (pl.col("t_seconds") < 60))

            if early.height >= 2:
                ask_clean = early.select(["ask_price", "ask_size"]).drop_nulls()
                bid_clean = early.select(["bid_price", "bid_size"]).drop_nulls()

                if ask_clean.height > 0:
                    out["max_ask_size"] = float(ask_clean.get_column("ask_size").max())
                    unique_asks = ask_clean.unique()
                    out["sum_unique_ask_states"] = float(unique_asks.get_column("ask_size").sum())
                    out["ask_states_count"] = int(unique_asks.height)

                if bid_clean.height > 0:
                    out["max_bid_size"] = float(bid_clean.get_column("bid_size").max())
                    unique_bids = bid_clean.unique()
                    out["sum_unique_bid_states"] = float(unique_bids.get_column("bid_size").sum())
        except Exception:
            pass

    # Trade volume in entry window
    tpath = _find_path(slug, "trades")
    if tpath is not None:
        try:
            df = pl.read_parquet(tpath)
            df = df.with_columns([
                pl.col("size").cast(pl.Float64, strict=False),
                ((pl.col("timestamp_us") - market_start_us) / 1e6).alias("t_seconds"),
            ])
            early = df.filter((pl.col("t_seconds") >= 0) & (pl.col("t_seconds") < 60))
            if early.height > 0:
                out["traded_volume_60s"] = float(early.get_column("size").sum())
        except Exception:
            pass

    return out


def extract(features_df: pl.DataFrame, n_workers: int = 8) -> pl.DataFrame:
    tasks = list(zip(
        features_df.get_column("slug").to_list(),
        features_df.get_column("start_ts").to_list(),
    ))
    print(f"  Extracting depth features for {len(tasks):,} markets ({n_workers} workers)...")
    with Pool(n_workers) as pool:
        results = pool.map(_extract_for_market, tasks)
    depth_df = pl.DataFrame(results)
    return features_df.join(depth_df, on="slug", how="left")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", default="5m", choices=["5m", "15m"])
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    in_path = os.path.join(DATA_DIR, f"features_{args.duration}_enriched_v3.parquet")
    out_path = os.path.join(DATA_DIR, f"features_{args.duration}_enriched_v4.parquet")

    df = pl.read_parquet(in_path)
    print(f"Loaded {df.height:,} markets from {in_path}")
    result = extract(df, n_workers=args.workers)
    result.write_parquet(out_path)
    print(f"Saved {result.height:,} rows × {len(result.columns)} cols to {out_path}")

    new_cols = ["max_ask_size", "max_bid_size", "sum_unique_ask_states",
                "sum_unique_bid_states", "ask_states_count", "traded_volume_60s"]
    print("\nNew column stats:")
    for c in new_cols:
        s = result.get_column(c).drop_nulls()
        if s.len() > 0:
            print(f"  {c}: n={s.len():,}  median={float(s.median()):.0f}  p75={float(s.quantile(0.75)):.0f}  p90={float(s.quantile(0.9)):.0f}")
