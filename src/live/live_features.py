"""Real-time feature computation for live markets.

Mirrors the offline feature pipeline (build_features.py + binance_spot_features.py)
but computes features from a single market's first 60 seconds of data, plus
Binance price buffer state, plus historical context (lag features).

Output: dict matching FEATURE_COLS used by the trained models.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from src.live.binance_client import PriceBuffer
from src.live.chainlink_client import ChainlinkClient
from src.live.market_session import MarketSession


# Same FEATURE_COLS as the trained models expect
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
    "spot_return_60s", "spot_return_300s", "spot_vs_fav_prob",
    "realized_vol_1h", "realized_vol_4h",
    "spot_momentum_5m", "spot_momentum_15m",
    "avg_cross_return", "cross_return_dispersion",
    "cross_coin_direction_agreement", "coin_vs_avg_return", "vol_ratio_1h_4h",
    "depth_ratio_bid_ask", "n_unique_traders",
    # Chainlink oracle features (Phase 7)
    "chainlink_price", "chainlink_age_s", "binance_vs_chainlink_bps",
    "chainlink_distance_to_trigger_bps",
    # Synthetic Chainlink Data Stream features (Phase 7b)
    "synthetic_cl_price", "synthetic_cl_spread_bps", "synthetic_cl_n_sources",
    "binance_vs_synthetic_cl_bps", "polymarket_vs_synthetic_cl_bps",
]


@dataclass
class HistoryTracker:
    """Tracks recent market outcomes per coin for lag features."""
    max_history: int = 10
    _by_coin: dict[str, deque] = field(default_factory=dict)

    def add(self, coin: str, total_vol: float, early_vol: float) -> None:
        if coin not in self._by_coin:
            self._by_coin[coin] = deque(maxlen=self.max_history)
        self._by_coin[coin].append({"total_vol": total_vol, "early_vol": early_vol})

    def lag(self, coin: str, n: int) -> dict | None:
        h = self._by_coin.get(coin)
        if not h or len(h) < n:
            return None
        return h[-n]

    def avg_vol(self, coin: str, window: int = 5) -> float:
        h = self._by_coin.get(coin)
        if not h:
            return 0.0
        recent = list(h)[-window:]
        return sum(r["total_vol"] for r in recent) / len(recent) if recent else 0.0

    def cross_coin_early(self, exclude_coin: str) -> float:
        """Sum of most-recent early_vol for all coins EXCEPT exclude_coin."""
        total = 0.0
        for coin, hist in self._by_coin.items():
            if coin == exclude_coin or not hist:
                continue
            total += float(hist[-1].get("early_vol", 0))
        return total


def compute_live_features(
    session: MarketSession,
    price_buffer: PriceBuffer,
    history: HistoryTracker,
    cross_coin_returns: dict[str, float] | None = None,
    chainlink_client: ChainlinkClient | None = None,
    synthetic_cl: dict | None = None,
) -> dict[str, float]:
    """Compute the full feature vector for a live market session.

    This is the live equivalent of the offline build_features.py pipeline.
    Returns a dict that can be turned into a feature row matching FEATURE_COLS.
    """
    feats: dict[str, float] = {}

    # ── Trade features (from session.trades within first 60s) ──
    market_start_ms = session.market.start_ts * 1000
    early_trades = [
        t for t in session.trades
        if 0 <= (t.timestamp_ms - market_start_ms) / 1000 < 60
    ]

    if len(early_trades) >= 2:
        sizes = np.array([t.size for t in early_trades])
        prices = np.array([t.price for t in early_trades])
        secs = np.array([(t.timestamp_ms - market_start_ms) / 1000 for t in early_trades])
        buy_mask = np.array([t.aggressor == "buy" for t in early_trades])

        total_vol = float(sizes.sum())
        buy_vol = float(sizes[buy_mask].sum())

        feats["early_vol"] = total_vol
        feats["log_early_vol"] = math.log1p(total_vol)
        feats["early_trades"] = float(len(early_trades))
        feats["buy_frac"] = buy_vol / total_vol if total_vol > 0 else 0.5
        feats["avg_trade_size"] = float(sizes.mean())
        feats["max_trade_size"] = float(sizes.max())
        feats["size_cv"] = float(sizes.std() / sizes.mean()) if sizes.mean() > 0 else 0
        feats["max_trade_pct"] = float(sizes.max() / total_vol) if total_vol > 0 else 0
        feats["price_range"] = float(prices.max() - prices.min())
        feats["abs_imbalance"] = abs(buy_vol - (total_vol - buy_vol)) / total_vol if total_vol > 0 else 0

        # Quarter buckets (15s each)
        for q in range(4):
            qmask = (secs >= q * 15) & (secs < (q + 1) * 15)
            feats[f"vol_q{q}"] = float(sizes[qmask].sum())
            feats[f"trades_q{q}"] = float(qmask.sum())
        feats["vol_decel"] = feats["vol_q3"] / feats["vol_q0"] if feats["vol_q0"] > 0 else 1.0
        feats["trade_decel"] = feats["trades_q3"] / feats["trades_q0"] if feats["trades_q0"] > 0 else 1.0

        # Inter-trade times
        if len(secs) >= 2:
            itts = np.diff(secs)
            itts = itts[itts >= 0]
            if len(itts) > 0:
                feats["mean_itt"] = float(itts.mean())
                feats["max_itt"] = float(itts.max())
                feats["itt_cv"] = float(itts.std() / itts.mean()) if itts.mean() > 0 else 0
            else:
                feats["mean_itt"] = feats["max_itt"] = feats["itt_cv"] = 0
        else:
            feats["mean_itt"] = feats["max_itt"] = feats["itt_cv"] = 0

        # Size entropy (simplified)
        feats["size_entropy"] = float(np.log1p(len(np.unique(sizes))))

    # ── Quote features (from session.quotes) ──
    if len(session.quotes) >= 2:
        spreads = [(q.ask_price - q.bid_price) for q in session.quotes
                   if q.ask_price is not None and q.bid_price is not None]
        if spreads:
            feats["mean_spread"] = float(np.mean(spreads))
            half = len(spreads) // 2
            feats["spread_widening"] = float(np.mean(spreads[half:]) - np.mean(spreads[:half]))
            feats["spread_at_60"] = spreads[-1]

        ask_sizes = [q.ask_size for q in session.quotes if q.ask_size is not None]
        bid_sizes = [q.bid_size for q in session.quotes if q.bid_size is not None]
        if ask_sizes:
            feats["ask_depth_60"] = math.log1p(ask_sizes[-1])
            feats["mean_ask_depth"] = float(np.mean(ask_sizes))
        if bid_sizes:
            feats["bid_depth_60"] = math.log1p(bid_sizes[-1])

        feats["quote_count"] = float(len(session.quotes))

    # ── Binance spot features ──
    coin = session.market.coin
    start_ts = session.market.start_ts

    # Use tick data (sub-second WebSocket) for short windows — kline data is
    # bucketed at minute boundaries and the candle covering [start_ts, start_ts+60]
    # hasn't closed yet at decision time, so kline-based returns are zero.
    # Fall back to klines for longer windows where ticks may not have history.
    feats["spot_return_60s"] = (
        price_buffer.tick_return(coin, float(start_ts), 60.0)
        or price_buffer.get_return(coin, start_ts, 60)
        or 0.0
    )
    feats["spot_return_300s"] = (
        price_buffer.tick_return(coin, float(start_ts), 300.0)
        or price_buffer.get_return(coin, start_ts, 300)
        or 0.0
    )
    feats["realized_vol_1h"] = price_buffer.get_realized_vol(coin, start_ts, 3600) or 0.0
    feats["realized_vol_4h"] = price_buffer.get_realized_vol(coin, start_ts, 14400) or 0.0
    feats["spot_momentum_5m"] = (
        price_buffer.tick_return(coin, float(start_ts - 300), 300.0)
        or price_buffer.get_return(coin, start_ts - 300, 300)
        or 0.0
    )
    feats["spot_momentum_15m"] = price_buffer.get_return(coin, start_ts - 900, 900) or 0.0

    # spot_vs_fav_prob: signed agreement between spot direction and market favorite
    fav_prob = feats.get("fav_prob", 0.5)
    if fav_prob == 0.5:
        # Estimate from quotes if not set elsewhere
        if "mean_spread" in feats and ask_sizes and bid_sizes:
            mid = (session.quotes[-1].bid_price + session.quotes[-1].ask_price) / 2
            fav_prob = max(mid, 1 - mid)
        feats["fav_prob"] = fav_prob

    market_expects_up = fav_prob > 0.5
    spot_up = feats["spot_return_60s"] > 0
    feats["spot_vs_fav_prob"] = (
        abs(feats["spot_return_60s"]) if market_expects_up == spot_up
        else -abs(feats["spot_return_60s"])
    )

    # ── Cross-coin ──
    if cross_coin_returns:
        all_returns = list(cross_coin_returns.values())
        if all_returns:
            feats["avg_cross_return"] = float(np.mean(all_returns))
            feats["cross_return_dispersion"] = float(np.std(all_returns))
            n_up = sum(1 for r in all_returns if r > 0)
            feats["cross_coin_direction_agreement"] = n_up / len(all_returns)
            this_coin_ret = cross_coin_returns.get(coin, 0.0)
            feats["coin_vs_avg_return"] = this_coin_ret - feats["avg_cross_return"]

    # vol_ratio
    if feats.get("realized_vol_4h", 0) > 0:
        feats["vol_ratio_1h_4h"] = feats["realized_vol_1h"] / feats["realized_vol_4h"]

    # ── 1-second Binance microstructure features (from tick buffer) ──
    # Computed but NOT yet in FEATURE_COLS — collected for the next retrain.
    import time as _time
    now_s = _time.time()
    market_close_s = float(session.market.start_ts + 60)  # end of entry window

    # Velocity at end of entry window (last 5 sec return)
    vel_5s = price_buffer.tick_return(coin, market_close_s - 5, 5.0)
    if vel_5s is not None:
        feats["spot_velocity_5s"] = vel_5s
    # Last 1 second
    vel_1s = price_buffer.tick_return(coin, market_close_s - 1, 1.0)
    if vel_1s is not None:
        feats["spot_velocity_1s"] = vel_1s
    # Acceleration: change in velocity over the last 10s vs prior 10s
    vel_recent = price_buffer.tick_return(coin, market_close_s - 10, 10.0)
    vel_earlier = price_buffer.tick_return(coin, market_close_s - 20, 10.0)
    if vel_recent is not None and vel_earlier is not None:
        feats["spot_acceleration"] = vel_recent - vel_earlier

    # Tick activity in entry window
    tick_buf = price_buffer._ticks.get(coin)
    if tick_buf is not None:
        window_start_ms = session.market.start_ts * 1000
        window_end_ms = window_start_ms + 60_000
        n_ticks = sum(1 for t in tick_buf if window_start_ms <= t.timestamp_ms <= window_end_ms)
        feats["tick_count_60s"] = float(n_ticks)
        # Micro-volatility over last 30s of entry window
        recent = [t.price for t in tick_buf
                  if (window_end_ms - 30_000) <= t.timestamp_ms <= window_end_ms]
        if len(recent) >= 5:
            mean_p = sum(recent) / len(recent)
            var = sum((p - mean_p) ** 2 for p in recent) / len(recent)
            feats["binance_micro_vol"] = (var ** 0.5) / mean_p if mean_p > 0 else 0.0

    # ── Synthetic Chainlink Data Stream features ──
    # synthetic_cl is a dict with keys: median_price, spread_bps, n_ok
    if synthetic_cl is not None and coin == "btc":
        median = float(synthetic_cl.get("median_price", 0))
        if median > 0:
            feats["synthetic_cl_price"] = median
            feats["synthetic_cl_spread_bps"] = float(synthetic_cl.get("spread_bps", 0))
            feats["synthetic_cl_n_sources"] = float(synthetic_cl.get("n_ok", 0))
            current_binance = price_buffer.latest_tick_price(coin) or price_buffer.get_price_at(coin, int(__import__("time").time()))
            if current_binance:
                feats["binance_vs_synthetic_cl_bps"] = (current_binance - median) / median * 10_000
            # Polymarket vs synthetic — use fav_prob converted to "implied price midpoint"
            fav_prob = feats.get("fav_prob", 0.5)
            # If fav is Up at price 0.65, implied resolution is biased upward
            # We don't have direct $ price from Polymarket — proxy via signed deviation from 0.5
            feats["polymarket_vs_synthetic_cl_bps"] = (fav_prob - 0.5) * 100  # signed bias

    # ── Chainlink oracle features ──
    if chainlink_client is not None and coin == "btc":
        try:
            round_data = chainlink_client.latest_round()
            feats["chainlink_price"] = round_data.price
            feats["chainlink_age_s"] = float(round_data.age_s)
            # Compare to current Binance price
            current_binance = price_buffer.get_price_at(coin, int(__import__("time").time()))
            if current_binance and round_data.price > 0:
                deviation_bps = (current_binance - round_data.price) / round_data.price * 10_000
                feats["binance_vs_chainlink_bps"] = deviation_bps
                # Distance to 50bps trigger threshold (positive = how far we still need to go)
                feats["chainlink_distance_to_trigger_bps"] = 50.0 - abs(deviation_bps)
        except Exception:
            pass

    # ── Lag features from history ──
    lag1 = history.lag(coin, 1)
    lag2 = history.lag(coin, 2)
    feats["prev_1_vol"] = lag1["total_vol"] if lag1 else 0.0
    feats["prev_2_vol"] = lag2["total_vol"] if lag2 else 0.0
    feats["prev_1_early_vol"] = lag1["early_vol"] if lag1 else 0.0
    feats["prev_2_early_vol"] = lag2["early_vol"] if lag2 else 0.0
    feats["avg5_vol"] = history.avg_vol(coin, 5)
    feats["cross_coin_early"] = history.cross_coin_early(exclude_coin=coin)

    # ── Time features ──
    hour_of_day = (start_ts // 3600) % 24
    feats["hour_sin"] = math.sin(2 * math.pi * hour_of_day / 24)
    feats["hour_cos"] = math.cos(2 * math.pi * hour_of_day / 24)

    # Fill any missing features with 0
    for c in FEATURE_COLS:
        feats.setdefault(c, 0.0)

    return feats


def features_to_array(feats: dict[str, float]) -> np.ndarray:
    """Convert feature dict to numpy array in FEATURE_COLS order."""
    return np.array([feats.get(c, 0.0) for c in FEATURE_COLS], dtype=np.float64).reshape(1, -1)
