"""Liquidity-aware stake sizer.

Wraps Kelly sizing with depth caps and slippage modeling.
Real Polymarket markets have limited orderbook depth — bets larger than
top-of-book size walk through multiple price levels, paying slippage.

This module:
1. Caps the Kelly stake at a fraction of estimated available depth
2. Adds slippage cost when stake consumes more than a threshold of depth
3. Returns the adjusted stake + estimated slippage cost
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class LiquidityAdjustedStake:
    raw_kelly_stake: float
    available_depth: float
    capped_stake: float
    depth_consumed_pct: float
    slippage_cost: float
    effective_stake: float  # capped_stake - slippage_cost


@dataclass
class LiquiditySizer:
    """Caps Kelly stakes by available orderbook depth.

    Args:
        max_depth_consumption: Max fraction of visible depth a single bet can take.
            E.g. 0.30 means never bet more than 30% of available top-of-book size.
        slippage_threshold: Below this depth fraction, no slippage. Above, linear slippage.
        slippage_rate: Slippage cost per unit of depth consumed above threshold.
            E.g. 0.02 means 2% slippage cost when consuming 100% of depth above threshold.
        depth_buffer: Multiplier on estimated depth to be conservative. E.g. 0.7 means
            assume actual depth is 70% of what features show (adverse selection).
    """
    max_depth_consumption: float = 0.30
    slippage_threshold: float = 0.10
    slippage_rate: float = 0.02
    depth_buffer: float = 0.7

    def estimate_depth(
        self,
        market_price: float,
        max_ask_size: float | None = None,
        traded_volume_60s: float | None = None,
        ask_depth_60_log: float | None = None,
        mean_ask_depth: float | None = None,
    ) -> float:
        """Estimate available depth in DOLLARS.

        Polymarket sizes are in shares; multiply by market_price to get dollars.

        Best proxy: max(max_ask_size, traded_volume_60s) — combines best snapshot
        with proven fillable volume during the entry window. Falls back to legacy
        proxies if not available.
        """
        depths_shares = []

        if max_ask_size is not None and not _is_nan(max_ask_size):
            depths_shares.append(max_ask_size)
        if traded_volume_60s is not None and not _is_nan(traded_volume_60s):
            depths_shares.append(traded_volume_60s)

        # Legacy fallbacks
        if not depths_shares:
            if ask_depth_60_log is not None and not _is_nan(ask_depth_60_log):
                depths_shares.append(math.exp(ask_depth_60_log) - 1)
            if mean_ask_depth is not None and not _is_nan(mean_ask_depth):
                depths_shares.append(mean_ask_depth)

        if not depths_shares:
            return 0.0

        raw_shares = max(depths_shares)
        return raw_shares * market_price * self.depth_buffer

    def adjust_stake(
        self,
        kelly_stake: float,
        market_price: float,
        max_ask_size: float | None = None,
        traded_volume_60s: float | None = None,
        ask_depth_60_log: float | None = None,
        mean_ask_depth: float | None = None,
    ) -> LiquidityAdjustedStake:
        """Adjust Kelly stake by available liquidity.

        Returns LiquidityAdjustedStake with capped stake and slippage cost.
        """
        depth = self.estimate_depth(
            market_price=market_price,
            max_ask_size=max_ask_size,
            traded_volume_60s=traded_volume_60s,
            ask_depth_60_log=ask_depth_60_log,
            mean_ask_depth=mean_ask_depth,
        )

        if depth <= 0:
            # No depth data — fall back to a small stake
            return LiquidityAdjustedStake(
                raw_kelly_stake=kelly_stake,
                available_depth=0.0,
                capped_stake=min(kelly_stake, 50.0),
                depth_consumed_pct=0.0,
                slippage_cost=0.0,
                effective_stake=min(kelly_stake, 50.0),
            )

        # Cap stake at max consumption % of depth
        max_stake = depth * self.max_depth_consumption
        capped_stake = min(kelly_stake, max_stake)

        # Compute depth consumption %
        depth_consumed = capped_stake / depth if depth > 0 else 0.0

        # Slippage: linear above threshold
        if depth_consumed > self.slippage_threshold:
            excess = depth_consumed - self.slippage_threshold
            slippage_cost = capped_stake * self.slippage_rate * (excess / 0.20)
        else:
            slippage_cost = 0.0

        return LiquidityAdjustedStake(
            raw_kelly_stake=kelly_stake,
            available_depth=depth,
            capped_stake=capped_stake,
            depth_consumed_pct=depth_consumed,
            slippage_cost=slippage_cost,
            effective_stake=capped_stake - slippage_cost,
        )


def _is_nan(x) -> bool:
    try:
        return math.isnan(x)
    except (TypeError, ValueError):
        return False
