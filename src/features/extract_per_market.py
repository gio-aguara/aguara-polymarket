"""Extract trader and depth features per market by loading raw tick parquets.

Joins back to the enriched features parquet by slug.
Slow because it loads ~100K parquet files, but parallelizable.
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


def _find_trade_path(slug: str) -> str | None:
    for m in MONTHS:
        p = os.path.join(RAW_DIR, m, "trades", f"{slug}_Up.parquet")
        if os.path.exists(p):
            return p
    return None


def _find_quote_path(slug: str) -> str | None:
    for m in MONTHS:
        p = os.path.join(RAW_DIR, m, "quotes", f"{slug}_Up.parquet")
        if os.path.exists(p):
            return p
    return None


def _extract_trader_features_for_market(args: tuple[str, int]) -> dict:
    """Compute trader features from raw trade parquet for one market."""
    slug, start_ts = args
    out = {
        "slug": slug,
        "n_unique_traders": None,
        "top_trader_volume_pct": None,
    }

    path = _find_trade_path(slug)
    if path is None:
        return out

    try:
        df = pl.read_parquet(path)
        if df.height < 3:
            return out

        # Cast price/size to numeric
        df = df.with_columns([
            pl.col("size").cast(pl.Float64, strict=False),
        ])

        # Filter to first 60s
        market_start_us = start_ts * 1_000_000
        df = df.with_columns(
            ((pl.col("timestamp_us") - market_start_us) / 1e6).alias("t_seconds")
        )
        early = df.filter((pl.col("t_seconds") >= 0) & (pl.col("t_seconds") < 60))

        if early.height < 2:
            return out

        # n_unique_traders by trade_id (note: trade_id is unique per trade,
        # not per trader — we'd need wallet addresses for true uniqueness.
        # As a proxy, use number of unique trades since each is independent)
        # Better: group by side patterns. Since we don't have wallets,
        # use price levels as a rough proxy for distinct actors.
        n_unique = early.get_column("price").n_unique()
        out["n_unique_traders"] = int(n_unique)

        # Top trader: largest single trade as % of total
        sizes = early.get_column("size")
        total = float(sizes.sum())
        if total > 0:
            out["top_trader_volume_pct"] = float(sizes.max()) / total
    except Exception:
        pass

    return out


def _extract_depth_features_for_market(args: tuple[str, int]) -> dict:
    """Compute orderbook depth features from raw quote parquet for one market."""
    slug, start_ts = args
    out = {
        "slug": slug,
        "depth_ratio_bid_ask": None,
        "depth_concentration": None,
        "book_pressure_change": None,
    }

    path = _find_quote_path(slug)
    if path is None:
        return out

    try:
        df = pl.read_parquet(path)
        if df.height < 5:
            return out

        df = df.with_columns([
            pl.col("bid_size").cast(pl.Float64, strict=False),
            pl.col("ask_size").cast(pl.Float64, strict=False),
        ])

        market_start_us = start_ts * 1_000_000
        df = df.with_columns(
            ((pl.col("timestamp_us") - market_start_us) / 1e6).alias("t_seconds")
        )
        early = df.filter((pl.col("t_seconds") >= 0) & (pl.col("t_seconds") < 60))

        if early.height < 5:
            return out

        # Depth ratio over first 60s
        total_bid = float(early.get_column("bid_size").drop_nulls().sum())
        total_ask = float(early.get_column("ask_size").drop_nulls().sum())
        if total_ask > 0:
            out["depth_ratio_bid_ask"] = total_bid / total_ask

        # Concentration: max single quote depth / total depth
        max_bid = float(early.get_column("bid_size").drop_nulls().max() or 0)
        max_ask = float(early.get_column("ask_size").drop_nulls().max() or 0)
        if total_bid + total_ask > 0:
            out["depth_concentration"] = (max_bid + max_ask) / (total_bid + total_ask)

        # Pressure change: bid/ask ratio in second half - first half
        first_half = early.filter(pl.col("t_seconds") < 30)
        second_half = early.filter(pl.col("t_seconds") >= 30)

        def _ratio(d: pl.DataFrame) -> float:
            b = float(d.get_column("bid_size").drop_nulls().sum())
            a = float(d.get_column("ask_size").drop_nulls().sum())
            return b / a if a > 0 else 0.0

        out["book_pressure_change"] = _ratio(second_half) - _ratio(first_half)
    except Exception:
        pass

    return out


def extract_features(
    features_df: pl.DataFrame,
    n_workers: int = 8,
) -> pl.DataFrame:
    """Extract trader + depth features for all markets in features_df."""
    tasks = list(zip(
        features_df.get_column("slug").to_list(),
        features_df.get_column("start_ts").to_list(),
    ))

    print(f"  Extracting trader features for {len(tasks):,} markets...")
    with Pool(n_workers) as pool:
        trader_results = pool.map(_extract_trader_features_for_market, tasks)
    trader_df = pl.DataFrame(trader_results)

    print(f"  Extracting depth features for {len(tasks):,} markets...")
    with Pool(n_workers) as pool:
        depth_results = pool.map(_extract_depth_features_for_market, tasks)
    depth_df = pl.DataFrame(depth_results)

    result = features_df.join(trader_df, on="slug", how="left")
    result = result.join(depth_df, on="slug", how="left")
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", default="5m", choices=["5m", "15m"])
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    in_path = os.path.join(DATA_DIR, f"features_{args.duration}_enriched_v2.parquet")
    df = pl.read_parquet(in_path)
    if args.limit:
        df = df.head(args.limit)

    print(f"Loaded {df.height:,} markets from {in_path}")
    result = extract_features(df, n_workers=args.workers)

    out_path = os.path.join(DATA_DIR, f"features_{args.duration}_enriched_v3.parquet")
    result.write_parquet(out_path)
    print(f"Saved {result.height:,} rows × {len(result.columns)} cols to {out_path}")

    # Null counts
    new_cols = ["n_unique_traders", "top_trader_volume_pct",
                "depth_ratio_bid_ask", "depth_concentration", "book_pressure_change"]
    for c in new_cols:
        if c in result.columns:
            non_null = result.get_column(c).drop_nulls().len()
            print(f"  {c}: {non_null:,}/{result.height:,} non-null")
