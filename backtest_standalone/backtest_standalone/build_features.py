#!/usr/bin/env python3
"""
Feature engineering for Polymarket crypto up/down markets (5m and 15m).

Loads trade + quote data for each market and computes a feature vector from the
first 60 seconds. Output: one row per market with ~49 features + targets.

Usage:
    python3 build_features.py --duration 5m
    python3 build_features.py --duration 15m
    python3 build_features.py --duration 5m --coins btc eth
"""

import argparse
import os
import re
import warnings
from multiprocessing import Pool

import numpy as np
import polars as pl
from scipy.stats import entropy

from config import (
    METADATA_PATH, TRADE_DIRS, QUOTE_DIRS, COINS,
    CRYPTO_FEE_RATE, RESULTS_DIR, DURATION_CONFIG, FEATURE_COLS,
)

warnings.filterwarnings("ignore", category=FutureWarning)


# ── Feature extraction from trades ────────────────────────────────────────────

def extract_trade_features(trades_df, market_start_us, entry_secs, market_secs):
    """Extract features from the first `entry_secs` of trade data."""
    if len(trades_df) == 0:
        return {}

    df = trades_df.clone()
    df = df.with_columns([
        pl.col("price").cast(pl.Float64),
        pl.col("size").cast(pl.Float64),
        ((pl.col("timestamp_us") - market_start_us) / 1e6).alias("secs")
    ])

    early = df.filter((pl.col("secs") >= 0) & (pl.col("secs") < entry_secs))
    if len(early) < 2:
        return {}

    total_vol = early.get_column("size").sum()
    buy_vol = early.filter(pl.col("side") == "buy").get_column("size").sum()

    feats = {}

    # Volume & trade counts
    feats["early_vol"] = total_vol
    feats["log_early_vol"] = np.log1p(total_vol)
    feats["early_trades"] = len(early)
    feats["buy_frac"] = buy_vol / total_vol if total_vol > 0 else 0.5

    # Volume in 15-second quarters
    for q in range(4):
        q_df = early.filter((pl.col("secs") >= q * 15) & (pl.col("secs") < (q + 1) * 15))
        feats[f"vol_q{q}"] = q_df.get_column("size").sum()
        feats[f"trades_q{q}"] = len(q_df)

    feats["vol_decel"] = (feats["vol_q3"] / feats["vol_q0"]) if feats["vol_q0"] > 0 else 1.0
    feats["trade_decel"] = (feats["trades_q3"] / feats["trades_q0"]) if feats["trades_q0"] > 0 else 1.0

    # Trade size stats
    sizes = early.get_column("size").to_numpy()
    feats["avg_trade_size"] = sizes.mean()
    feats["max_trade_size"] = sizes.max()
    feats["size_cv"] = sizes.std() / sizes.mean() if sizes.mean() > 0 else 0
    feats["max_trade_pct"] = sizes.max() / total_vol if total_vol > 0 else 0

    # Size entropy
    if len(sizes) >= 5:
        log_sizes = np.log1p(sizes)
        hist, _ = np.histogram(log_sizes, bins=min(10, len(np.unique(log_sizes))))
        feats["size_entropy"] = entropy(hist + 1e-10)
    else:
        feats["size_entropy"] = 0

    # Inter-trade time stats
    secs_arr = early.get_column("secs").to_numpy()
    if len(secs_arr) >= 2:
        itts = np.diff(secs_arr)
        itts = itts[itts >= 0]
        if len(itts) > 0:
            feats["mean_itt"] = itts.mean()
            feats["max_itt"] = itts.max()
            feats["itt_cv"] = itts.std() / itts.mean() if itts.mean() > 0 else 0
        else:
            feats["mean_itt"] = feats["max_itt"] = feats["itt_cv"] = 0
    else:
        feats["mean_itt"] = feats["max_itt"] = feats["itt_cv"] = 0

    # Price features
    prices = early.get_column("price").to_numpy()
    feats["price_range"] = prices.max() - prices.min()
    feats["vwap_60"] = np.average(prices, weights=sizes) if total_vol > 0 else prices.mean()

    # Order flow imbalance
    feats["abs_imbalance"] = abs(buy_vol - (total_vol - buy_vol)) / total_vol if total_vol > 0 else 0

    # VWAP at entry bucket (60-120s)
    entry_window = df.filter((pl.col("secs") >= entry_secs) & (pl.col("secs") < entry_secs + 60))
    if len(entry_window) >= 1:
        feats["vwap_entry"] = np.average(
            entry_window.get_column("price").to_numpy(),
            weights=entry_window.get_column("size").to_numpy()
        )
    else:
        feats["vwap_entry"] = np.nan

    # Full market volume (target computation)
    full = df.filter((pl.col("secs") >= 0) & (pl.col("secs") < market_secs))
    feats["total_vol"] = full.get_column("size").sum()
    late = df.filter((pl.col("secs") >= entry_secs) & (pl.col("secs") < market_secs))
    feats["late_vol"] = late.get_column("size").sum()

    return feats


# ── Feature extraction from quotes ────────────────────────────────────────────

def extract_quote_features(quotes_df, market_start_us, entry_secs):
    """Extract features from the first `entry_secs` of quote data."""
    if quotes_df is None or len(quotes_df) == 0:
        return {}

    df = quotes_df.clone()
    cast_exprs = [pl.col(col).cast(pl.Float64, strict=False) for col in ["bid_price", "bid_size", "ask_price", "ask_size"]]
    df = df.with_columns(cast_exprs)
    df = df.with_columns(((pl.col("timestamp_us") - market_start_us) / 1e6).alias("secs"))

    early = df.filter((pl.col("secs") >= 0) & (pl.col("secs") < entry_secs))
    if len(early) < 2:
        return {}

    feats = {}

    early = early.with_columns((pl.col("ask_price") - pl.col("bid_price")).alias("spread"))
    valid_spread = early.get_column("spread").drop_nulls()
    if len(valid_spread) > 0:
        feats["mean_spread"] = valid_spread.mean()
        first_half = valid_spread[: len(valid_spread) // 2]
        second_half = valid_spread[len(valid_spread) // 2 :]
        feats["spread_widening"] = second_half.mean() - first_half.mean()
        feats["spread_at_60"] = valid_spread[-1]
    else:
        feats["mean_spread"] = feats["spread_widening"] = feats["spread_at_60"] = np.nan

    valid_ask = early.get_column("ask_size").drop_nulls()
    valid_bid = early.get_column("bid_size").drop_nulls()
    feats["ask_depth_60"] = np.log1p(valid_ask[-1]) if len(valid_ask) > 0 else np.nan
    feats["bid_depth_60"] = np.log1p(valid_bid[-1]) if len(valid_bid) > 0 else np.nan
    feats["mean_ask_depth"] = valid_ask.mean() if len(valid_ask) > 0 else np.nan

    feats["quote_count"] = len(early)
    first_30 = early.filter(pl.col("secs") < 30)
    last_30 = early.filter(pl.col("secs") >= 30)
    feats["quote_rate_decel"] = len(last_30) / max(len(first_30), 1)

    # Calculate OFI
    df_valid = early.drop_nulls(subset=['bid_price', 'bid_size', 'ask_price', 'ask_size'])
    if len(df_valid) >= 2:
        df_valid = df_valid.with_columns([
            pl.col('bid_price').shift(1).alias('prev_bid'),
            pl.col('bid_size').shift(1).alias('prev_bid_size'),
            pl.col('ask_price').shift(1).alias('prev_ask'),
            pl.col('ask_size').shift(1).alias('prev_ask_size')
        ])

        df_valid = df_valid.with_columns([
            (pl.when(pl.col('bid_price') >= pl.col('prev_bid')).then(pl.col('bid_size')).otherwise(0) -
             pl.when(pl.col('bid_price') <= pl.col('prev_bid')).then(pl.col('prev_bid_size')).otherwise(0)).alias('bid_change'),
            (pl.when(pl.col('ask_price') <= pl.col('prev_ask')).then(pl.col('ask_size')).otherwise(0) -
             pl.when(pl.col('ask_price') >= pl.col('prev_ask')).then(pl.col('prev_ask_size')).otherwise(0)).alias('ask_change')
        ])

        df_valid = df_valid.with_columns((pl.col('bid_change') - pl.col('ask_change')).alias('ofi'))
        feats["ofi_60"] = df_valid.get_column("ofi").sum()

        # Time-decayed OFI (half-life of ~7 seconds)
        weights = np.exp((df_valid.get_column("secs").to_numpy() - entry_secs) / 10.0)
        feats["decayed_ofi"] = (df_valid.get_column("ofi").to_numpy() * weights).sum()

        # Micro price at the end
        last = df_valid.row(-1, named=True)
        if last['bid_size'] + last['ask_size'] > 0:
            feats["micro_price"] = (last['bid_price'] * last['ask_size'] + last['ask_price'] * last['bid_size']) / (last['bid_size'] + last['ask_size'])
        else:
            feats["micro_price"] = (last['bid_price'] + last['ask_price']) / 2

        # Quote-based VWAP
        df_valid_mid = (df_valid.get_column("bid_price") + df_valid.get_column("ask_price")) / 2
        df_valid_depth = df_valid.get_column("bid_size") + df_valid.get_column("ask_size")
        if df_valid_depth.sum() > 0:
            feats["vwap_quote_60"] = np.average(df_valid_mid.to_numpy(), weights=df_valid_depth.to_numpy())
        else:
            feats["vwap_quote_60"] = df_valid_mid.mean() if len(df_valid_mid) > 0 else 0.5
    else:
        feats["ofi_60"] = 0.0

    # Momentum Indicators (MACD and RSI)
    if len(df_valid) >= 5:
        df_valid = df_valid.with_columns([
            ((pl.col('bid_price') + pl.col('ask_price')) / 2).alias('mid_price'),
            pl.col('secs').cast(pl.Int32).alias('sec_int')
        ])

        sec_bars_df = df_valid.group_by('sec_int').last().sort('sec_int')
        
        full_secs = pl.DataFrame({"sec_int": range(int(entry_secs))}).with_columns(pl.col("sec_int").cast(pl.Int32))
        sec_bars_df = full_secs.join(sec_bars_df.select(['sec_int', 'mid_price']), on='sec_int', how='left')
        sec_bars = sec_bars_df.get_column("mid_price").fill_null(strategy="forward")

        if len(sec_bars.drop_nulls()) >= 13:
            sec_bars = sec_bars.fill_null(strategy="backward")

            ema_5 = sec_bars.ewm_mean(span=5, adjust=False)
            ema_13 = sec_bars.ewm_mean(span=13, adjust=False)
            macd = ema_5 - ema_13
            macd_signal = macd.ewm_mean(span=4, adjust=False)
            macd_hist = macd - macd_signal

            feats["macd_5_13"] = macd[-1]
            feats["macd_signal"] = macd_signal[-1]
            feats["macd_hist"] = macd_hist[-1]

            delta = sec_bars.diff()
            gain = pl.when(delta > 0).then(delta).otherwise(0).fill_null(0)
            loss = pl.when(delta < 0).then(-delta).otherwise(0).fill_null(0)

            avg_gain = gain.rolling_mean(window_size=5, min_samples=1)
            avg_loss = loss.rolling_mean(window_size=5, min_samples=1)

            rs = avg_gain / avg_loss
            rsi = pl.when(avg_loss == 0).then(100.0).otherwise(100.0 - (100.0 / (1.0 + rs)))
            feats["rsi_5"] = rsi[-1]
        else:
            feats["macd_5_13"] = 0.0
            feats["macd_signal"] = 0.0
            feats["macd_hist"] = 0.0
            feats["rsi_5"] = 50.0
        feats["micro_price"] = 0.5
        feats["decayed_ofi"] = 0.0
    else:
        feats["macd_5_13"] = 0.0
        feats["macd_signal"] = 0.0
        feats["macd_hist"] = 0.0
        feats["rsi_5"] = 50.0
        feats["micro_price"] = 0.5
        feats["decayed_ofi"] = 0.0

    return feats


# ── Process one market ────────────────────────────────────────────────────────

# Module-level variables set by build_features() before multiprocessing
_entry_secs = 60
_market_secs = 300
_trade_dirs_list: list[str] = []
_quote_dirs_list: list[str] = []


def _process_market(args):
    """Process a single market: load trades + quotes, compute features + targets."""
    slug, coin, start_ts, up_won = args

    market_start_us = start_ts * 1_000_000

    # Load Up trades
    up_trades = None
    total_down_vol = 0.0
    for tdir in _trade_dirs_list:
        fpath = os.path.join(tdir, f"{slug}_Up.parquet")
        if os.path.exists(fpath):
            try:
                up_trades = pl.read_parquet(fpath)
                dp = os.path.join(tdir, f"{slug}_Down.parquet")
                if os.path.exists(dp):
                    total_down_vol = pl.read_parquet(dp).get_column("size").cast(pl.Float64).sum()
                break
            except Exception:
                continue

    if up_trades is None or len(up_trades) < 3:
        return None

    trade_feats = extract_trade_features(up_trades, market_start_us, _entry_secs, _market_secs)
    if not trade_feats or "vwap_entry" not in trade_feats or np.isnan(trade_feats["vwap_entry"]):
        return None

    trade_feats["total_vol"] += total_down_vol

    # Load quotes
    quotes = None
    for qdir in _quote_dirs_list:
        fpath = os.path.join(qdir, f"{slug}_Up.parquet")
        if os.path.exists(fpath):
            try:
                quotes = pl.read_parquet(fpath)
                break
            except Exception:
                continue

    quote_feats = extract_quote_features(quotes, market_start_us, _entry_secs) if quotes is not None else {}

    row = {"slug": slug, "coin": coin, "start_ts": start_ts, "up_won": up_won}
    row.update(trade_feats)
    row.update(quote_feats)

    # dist_to_vwap
    if "vwap_quote_60" in row and "micro_price" in row:
        row["dist_to_vwap"] = row["micro_price"] - row["vwap_quote_60"]
    elif "vwap_60" in row and "micro_price" in row:
        row["dist_to_vwap"] = row["micro_price"] - row["vwap_60"]
    else:
        row["dist_to_vwap"] = 0.0

    mid = row.get("vwap_entry", 0.5)
    fav_prob = max(mid, 1 - mid)
    fav_is_up = mid > 0.5
    fav_won = fav_is_up == up_won

    row["fav_prob"] = fav_prob
    row["fav_is_up"] = fav_is_up
    row["fav_won"] = fav_won

    entry_price = fav_prob
    if entry_price > 0.97:
        return None
    fee = (100 / entry_price) * CRYPTO_FEE_RATE * entry_price * (1 - entry_price)
    pnl = (100 * (1 / entry_price - 1) - fee) if fav_won else (-100 - fee)
    row["pnl"] = pnl
    row["is_profitable"] = int(pnl > 0)

    return row


def build_features(duration="5m", coins=None, months=None, cache=True, entry_secs=None):
    """Build feature DataFrame for all markets of given duration."""
    global _entry_secs, _market_secs, _trade_dirs_list, _quote_dirs_list

    coins = coins or COINS
    dcfg = DURATION_CONFIG[duration]
    effective_entry_secs = int(entry_secs) if entry_secs is not None else dcfg["entry_secs"]
    _entry_secs = effective_entry_secs
    _market_secs = dcfg["market_secs"]
    all_months = months or (dcfg["train_months"] + dcfg["test_months"])

    # Check cache
    entry_suffix = f"_entry{effective_entry_secs}s" if effective_entry_secs != dcfg["entry_secs"] else ""
    cache_key = f"features_{duration}{entry_suffix}_{'_'.join(sorted(coins))}_{'_'.join(sorted(all_months))}"
    cache_path = os.path.join(RESULTS_DIR, f"{cache_key}.parquet")
    if cache and os.path.exists(cache_path):
        print(f"Loading cached features from {cache_path}")
        return pl.read_parquet(cache_path)

    meta = pl.read_parquet(METADATA_PATH)

    _trade_dirs_list = [TRADE_DIRS[m] for m in all_months
                        if m in TRADE_DIRS and os.path.exists(TRADE_DIRS.get(m, ""))]
    _quote_dirs_list = [QUOTE_DIRS[m] for m in all_months
                        if m in QUOTE_DIRS and os.path.exists(QUOTE_DIRS.get(m, ""))]

    tasks = []
    seen = set()
    for coin in coins:
        prefix = f"{coin}-updown-{duration}-"
        coin_meta = meta.filter(pl.col("event_slug").str.starts_with(prefix).fill_null(False))
        results = dict(zip(coin_meta.get_column("event_slug").to_list(), coin_meta.get_column("result_id").to_list()))

        for tdir in _trade_dirs_list:
            if not os.path.exists(tdir):
                continue
            for f in os.listdir(tdir):
                if not f.startswith(prefix) or "_Up" not in f:
                    continue
                slug = f.replace("_Up.parquet", "")
                if slug in seen:
                    continue
                seen.add(slug)

                match = re.search(r"(\d{10})", slug)
                if not match:
                    continue
                ts = int(match.group(1))
                result = results.get(slug)
                if result not in ("0", "1"):
                    continue
                up_won = result == "0"
                tasks.append((slug, coin, ts, up_won))

    print(f"Processing {len(tasks)} {duration} markets across {', '.join(coins)}...")

    with Pool(8) as pool:
        rows = pool.map(_process_market, tasks)

    rows = [r for r in rows if r is not None]
    df = pl.DataFrame(rows)
    
    df = df.with_columns(
        pl.from_epoch(pl.col("start_ts"), time_unit="s").dt.replace_time_zone("UTC").alias("date")
    )
    df = df.with_columns(
        pl.col("date").dt.strftime("%Y-%m").alias("month"),
        pl.col("date").dt.strftime("%Y-W%W").alias("year_week"),
        pl.col("date").dt.hour().alias("hour"),
        (pl.col("date").dt.weekday() - 1).alias("dow")
    )

    # Volume terciles per coin
    df = df.with_columns(pl.lit("MED").alias("vol_group"))
    for coin in df.get_column("coin").unique():
        mask = pl.col("coin") == coin
        subset = df.filter(mask).get_column("total_vol")
        if len(subset) > 0:
            v33 = subset.quantile(0.333)
            v66 = subset.quantile(0.666)
            df = df.with_columns(
                pl.when(mask & (pl.col("total_vol") <= v33)).then(pl.lit("LOW"))
                .when(mask & (pl.col("total_vol") > v66)).then(pl.lit("HIGH"))
                .otherwise(pl.col("vol_group")).alias("vol_group")
            )

    # Lag features
    df = df.sort(["coin", "start_ts"])
    df = df.with_columns([
        pl.col("total_vol").shift(1).over("coin").alias("prev_1_vol"),
        pl.col("early_vol").shift(1).over("coin").alias("prev_1_early_vol"),
        pl.col("total_vol").shift(2).over("coin").alias("prev_2_vol"),
        pl.col("early_vol").shift(2).over("coin").alias("prev_2_early_vol"),
    ])
    df = df.with_columns(
        pl.col("total_vol").shift(1).rolling_mean(window_size=5, min_samples=1).over("coin").alias("avg5_vol")
    )

    # Cross-coin early volume
    ts_early = df.group_by("start_ts").agg(pl.col("early_vol").sum().alias("total_cross_early"))
    df = df.join(ts_early, on="start_ts", how="left")
    df = df.with_columns((pl.col("total_cross_early") - pl.col("early_vol")).alias("cross_coin_early"))
    df = df.drop("total_cross_early")

    # Cyclical time
    df = df.with_columns([
        (2 * np.pi * pl.col("hour") / 24).sin().alias("hour_sin"),
        (2 * np.pi * pl.col("hour") / 24).cos().alias("hour_cos")
    ])

    df = df.sort("start_ts")
    print(f"Built features for {len(df)} {duration} markets")
    
    coins_agg = df.group_by('coin').len()
    coins_dict = dict(zip(coins_agg.get_column('coin').to_list(), coins_agg.get_column('len').to_list()))
    print(f"  Coins: {coins_dict}")
    
    months_agg = df.group_by('month').len()
    months_dict = dict(zip(months_agg.get_column('month').to_list(), months_agg.get_column('len').to_list()))
    print(f"  Months: {months_dict}")
    
    print(f"  Profitable: {df.get_column('is_profitable').mean():.1%}")

    if cache:
        df.write_parquet(cache_path)
        print(f"  Cached to {cache_path}")

    return df


def get_feature_matrix(df, feature_cols=None):
    """Get X matrix, filling NaNs with median."""
    cols = feature_cols or FEATURE_COLS
    available = [c for c in cols if c in df.columns]
    X = df.select(available)
    exprs = []
    for col in available:
        col_s = X.get_column(col)
        if col_s.null_count() > 0 or (col_s.dtype in [pl.Float32, pl.Float64] and col_s.is_nan().any()):
            valid_series = col_s.filter(~col_s.is_null())
            if valid_series.dtype in [pl.Float32, pl.Float64]:
                valid_series = valid_series.filter(~valid_series.is_nan())
            if len(valid_series) > 0:
                median_val = valid_series.median()
            else:
                median_val = 0.0
            
            exprs.append(
                pl.when(pl.col(col).is_null() | pl.col(col).is_nan())
                .then(pl.lit(median_val))
                .otherwise(pl.col(col))
                .alias(col)
            )
    if exprs:
        X = X.with_columns(exprs)
    return X, available


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", default="5m", choices=["5m", "15m"])
    parser.add_argument("--coins", nargs="+", default=COINS)
    parser.add_argument("--months", nargs="+", help="Override months to include")
    parser.add_argument("--entry-secs", type=int, help="Override entry window in seconds")
    args = parser.parse_args()
    build_features(args.duration, args.coins, months=args.months, entry_secs=args.entry_secs)
