"""Binance spot price features for Polymarket markets.

Joins Binance 1m kline data with market timestamps to compute:
- Price at market open, return during entry window
- Price vs implied strike
- Realized volatility, momentum
- Cross-coin directional agreement
"""

from __future__ import annotations

import os

import numpy as np
import polars as pl


DATA_DIR = os.path.join(
    os.path.dirname(__file__), "..", "..",
    "backtest_standalone", "backtest_standalone", "data"
)
BINANCE_DIR = os.path.join(DATA_DIR, "binance")


def load_klines(coin: str) -> pl.DataFrame:
    """Load 1m klines for a coin."""
    path = os.path.join(BINANCE_DIR, f"{coin}_1m_klines.parquet")
    return pl.read_parquet(path)


def _get_price_at_ts(klines: pl.DataFrame, ts_seconds: int) -> float | None:
    """Get close price at the 1m candle containing timestamp."""
    row = klines.filter(pl.col("timestamp_s") <= ts_seconds).tail(1)
    if row.height == 0:
        return None
    return float(row.get_column("close")[0])


def _get_return_window(klines: pl.DataFrame, start_ts: int, window_secs: int) -> float | None:
    """Get return over a window starting at start_ts."""
    p_start = _get_price_at_ts(klines, start_ts)
    p_end = _get_price_at_ts(klines, start_ts + window_secs)
    if p_start is None or p_end is None or p_start == 0:
        return None
    return (p_end - p_start) / p_start


def _get_realized_vol(klines: pl.DataFrame, end_ts: int, lookback_secs: int) -> float | None:
    """Get realized volatility (std of 1m returns) over lookback window."""
    start_ts = end_ts - lookback_secs
    window = klines.filter(
        (pl.col("timestamp_s") >= start_ts) & (pl.col("timestamp_s") <= end_ts)
    )
    if window.height < 5:
        return None
    returns = window.get_column("close").pct_change().drop_nulls()
    if returns.len() < 5:
        return None
    return float(returns.std()) * np.sqrt(60)  # annualize to per-minute


def compute_binance_features_for_markets(
    markets_df: pl.DataFrame,
) -> pl.DataFrame:
    """Add Binance spot price features to a markets DataFrame.

    Expects markets_df to have 'coin', 'start_ts' columns.
    Returns df with new feature columns added.
    """
    # Load all klines
    klines_by_coin: dict[str, pl.DataFrame] = {}
    coins = markets_df.get_column("coin").unique().to_list()
    for coin in coins:
        try:
            klines_by_coin[coin] = load_klines(coin).sort("timestamp_s")
        except FileNotFoundError:
            print(f"  Warning: no Binance data for {coin}, skipping")

    # Vectorized approach: for each market, look up Binance data
    records = markets_df.to_dicts()
    new_cols: dict[str, list] = {
        "spot_price_at_open": [],
        "spot_return_60s": [],
        "spot_return_300s": [],
        "spot_vs_fav_prob": [],
        "realized_vol_1h": [],
        "realized_vol_4h": [],
        "spot_momentum_5m": [],
        "spot_momentum_15m": [],
    }

    for row in records:
        coin = row["coin"]
        start_ts = int(row["start_ts"])
        fav_prob = float(row.get("fav_prob", 0.5))

        kl = klines_by_coin.get(coin)
        if kl is None:
            for k in new_cols:
                new_cols[k].append(None)
            continue

        # Price at market open
        p_open = _get_price_at_ts(kl, start_ts)
        new_cols["spot_price_at_open"].append(p_open)

        # Returns during entry window
        new_cols["spot_return_60s"].append(_get_return_window(kl, start_ts, 60))
        new_cols["spot_return_300s"].append(_get_return_window(kl, start_ts, 300))

        # Spot direction vs market favorite
        # If fav_prob > 0.5, market expects "Up" to win
        # spot_return > 0 means price went up
        # Agreement = both positive or both negative
        ret_60 = new_cols["spot_return_60s"][-1]
        if ret_60 is not None:
            market_expects_up = fav_prob > 0.5
            spot_went_up = ret_60 > 0
            new_cols["spot_vs_fav_prob"].append(
                abs(ret_60) if (market_expects_up == spot_went_up) else -abs(ret_60)
            )
        else:
            new_cols["spot_vs_fav_prob"].append(None)

        # Realized volatility
        new_cols["realized_vol_1h"].append(_get_realized_vol(kl, start_ts, 3600))
        new_cols["realized_vol_4h"].append(_get_realized_vol(kl, start_ts, 14400))

        # Momentum (return over lookback period ending at market open)
        new_cols["spot_momentum_5m"].append(_get_return_window(kl, start_ts - 300, 300))
        new_cols["spot_momentum_15m"].append(_get_return_window(kl, start_ts - 900, 900))

    # Add columns to DataFrame
    result = markets_df.clone()
    for col_name, values in new_cols.items():
        result = result.with_columns(
            pl.Series(name=col_name, values=values).cast(pl.Float64)
        )

    return result


def compute_cross_coin_features(markets_df: pl.DataFrame) -> pl.DataFrame:
    """Add cross-coin directional features.

    For markets at the same start_ts, compute agreement across coins.
    """
    # Group by start_ts, compute directional metrics
    if "spot_return_60s" not in markets_df.columns:
        return markets_df

    # For each timestamp, count how many coins have positive return
    ts_direction = (
        markets_df
        .filter(pl.col("spot_return_60s").is_not_null())
        .group_by("start_ts")
        .agg([
            (pl.col("spot_return_60s") > 0).sum().alias("n_coins_up"),
            pl.col("spot_return_60s").count().alias("n_coins_total"),
            pl.col("spot_return_60s").mean().alias("avg_cross_return"),
            pl.col("spot_return_60s").std().alias("cross_return_dispersion"),
        ])
    )

    result = markets_df.join(ts_direction, on="start_ts", how="left")

    # Direction agreement: what fraction of coins agree
    result = result.with_columns(
        (pl.col("n_coins_up") / pl.col("n_coins_total").clip(lower_bound=1))
        .alias("cross_coin_direction_agreement")
    )

    # This coin vs average: is this coin's return above or below average?
    result = result.with_columns(
        (pl.col("spot_return_60s") - pl.col("avg_cross_return"))
        .alias("coin_vs_avg_return")
    )

    return result.drop(["n_coins_up", "n_coins_total"])


def compute_volatility_regime(markets_df: pl.DataFrame) -> pl.DataFrame:
    """Add volatility regime classification."""
    if "realized_vol_1h" not in markets_df.columns:
        return markets_df

    # Per-coin volatility terciles
    result = markets_df.with_columns(
        pl.lit("MED").alias("vol_regime_1h"),
    )

    for coin in result.get_column("coin").unique().to_list():
        mask = pl.col("coin") == coin
        vol_col = result.filter(mask).get_column("realized_vol_1h").drop_nulls()
        if vol_col.len() < 10:
            continue
        p33 = float(vol_col.quantile(0.33))
        p66 = float(vol_col.quantile(0.66))

        result = result.with_columns(
            pl.when(mask & (pl.col("realized_vol_1h") <= p33))
            .then(pl.lit("LOW"))
            .when(mask & (pl.col("realized_vol_1h") > p66))
            .then(pl.lit("HIGH"))
            .otherwise(pl.col("vol_regime_1h"))
            .alias("vol_regime_1h")
        )

    # Vol ratio: short/long term
    result = result.with_columns(
        (pl.col("realized_vol_1h") / pl.col("realized_vol_4h").clip(lower_bound=1e-10))
        .alias("vol_ratio_1h_4h")
    )

    return result


if __name__ == "__main__":
    # Quick test
    df = pl.read_parquet(os.path.join(DATA_DIR, "features_15m.parquet"))
    sample = df.head(100)

    print("Computing Binance features for 100 sample markets...")
    result = compute_binance_features_for_markets(sample)
    result = compute_cross_coin_features(result)
    result = compute_volatility_regime(result)

    new_cols = [c for c in result.columns if c not in df.columns]
    print(f"\nNew columns ({len(new_cols)}):")
    for c in new_cols:
        non_null = result.get_column(c).drop_nulls().len()
        print(f"  {c}: {non_null}/100 non-null")
