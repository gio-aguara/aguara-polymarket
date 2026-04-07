"""Configuration for standalone backtest."""

import os

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
RAW_DIR = os.path.join(DATA_DIR, "raw")
RESULTS_DIR = os.path.join(os.path.dirname(__file__), "results")
os.makedirs(RESULTS_DIR, exist_ok=True)

METADATA_PATH = os.path.join(DATA_DIR, "markets_metadata.parquet")

TRADE_DIRS = {
    "2025-12": os.path.join(RAW_DIR, "2025-12", "trades"),
    "2026-01": os.path.join(RAW_DIR, "2026-01", "trades"),
    "2026-02": os.path.join(RAW_DIR, "2026-02", "trades"),
    "2026-03": os.path.join(RAW_DIR, "2026-03", "trades"),
}

QUOTE_DIRS = {
    "2025-12": os.path.join(RAW_DIR, "2025-12", "quotes"),
    "2026-01": os.path.join(RAW_DIR, "2026-01", "quotes"),
    "2026-02": os.path.join(RAW_DIR, "2026-02", "quotes"),
    "2026-03": os.path.join(RAW_DIR, "2026-03", "quotes"),
}

COINS = ["btc", "eth", "sol", "xrp"]
CRYPTO_FEE_RATE = 0.072

FEATURE_COLS = [
    "early_vol", "log_early_vol", "early_trades", "fav_prob", "buy_frac",
    "avg_trade_size", "max_trade_size", "size_entropy",
    "vol_decel", "trade_decel",
    "prev_1_vol", "prev_2_vol", "avg5_vol",
    "hour_sin", "hour_cos",
    # Microstructure
    "size_cv", "max_trade_pct", "abs_imbalance", "price_range",
    "mean_itt", "max_itt", "itt_cv",
    # Volume quarters
    "vol_q0", "vol_q1", "vol_q2", "vol_q3",
    "trades_q0", "trades_q1", "trades_q2", "trades_q3",
    # Quote features
    "mean_spread", "spread_widening", "spread_at_60",
    "ask_depth_60", "bid_depth_60", "mean_ask_depth",
    "quote_count", "quote_rate_decel",
    # Cross-coin & lag
    "cross_coin_early",
    "prev_1_early_vol", "prev_2_early_vol",
    "ofi_60",
    "macd_5_13",
    "macd_signal",
    "macd_hist",
    "rsi_5",
    "micro_price",
    "dist_to_vwap",
    "decayed_ofi",
]

# ── Duration presets ──────────────────────────────────────────────────────────

DURATION_CONFIG = {
    "5m": {
        "market_secs": 300,
        "entry_secs": 60,
        "train_months": ["2026-02"],
        "test_months": ["2026-03"],
    },
    "15m": {
        "market_secs": 900,
        "entry_secs": 60,
        "train_months": ["2025-12", "2026-01", "2026-02"],
        "test_months": ["2026-03"],
    },
}
