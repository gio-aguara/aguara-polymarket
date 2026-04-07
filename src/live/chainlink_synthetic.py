"""Synthetic Chainlink Data Stream BTC/USD aggregator.

Replicates how Chainlink Data Streams aggregate spot prices from a basket
of exchanges. Polymarket BTC up/down markets resolve against the actual
Data Streams price, but Data Streams require institutional API credentials
to access directly. By aggregating the same exchange basket locally we
get a sub-second approximation that should track the real feed within
1-2 bps under normal conditions.

Aggregation method (matches Chainlink Data Streams documentation):
1. Fetch latest price from N exchanges
2. Drop any failed/stale fetches
3. Compute trimmed median (drop top + bottom)
4. Track dispersion (max-min spread) as a quality signal

Dispersion is itself a feature: high dispersion = uncertain consensus
= more chance Polymarket is mispriced vs the eventual resolution.
"""

from __future__ import annotations

import asyncio
import statistics
import time
from dataclasses import dataclass, field
from typing import Any

from src.live.exchange_fetchers import fetch_all_btc_prices


@dataclass
class SyntheticPrice:
    """One snapshot of the locally-aggregated multi-exchange price."""
    timestamp_ms: int
    median_price: float
    trimmed_median: float
    mean_price: float
    n_exchanges: int
    n_ok: int
    spread_bps: float  # (max - min) / median in bps
    stddev_bps: float  # std / median in bps
    raw_prices: dict[str, float] = field(default_factory=dict)
    raw_ok: dict[str, bool] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.n_ok >= 3  # need at least 3 sources for a reliable median


@dataclass
class SyntheticAggregator:
    """Computes a synthetic Chainlink Data Stream BTC/USD price.

    Caches the most recent reading and refreshes on demand or on a schedule.
    """
    cache_ttl_s: float = 1.0  # don't refetch within this window
    min_sources: int = 3

    _last: SyntheticPrice | None = field(default=None, init=False)

    async def fetch(self, force: bool = False) -> SyntheticPrice:
        """Fetch fresh prices from all exchanges and compute synthetic value."""
        now_ms = int(time.time() * 1000)
        if (
            not force
            and self._last is not None
            and (now_ms - self._last.timestamp_ms) / 1000 < self.cache_ttl_s
        ):
            return self._last

        results = await fetch_all_btc_prices()
        return self._aggregate(results, now_ms)

    def _aggregate(self, results: list[dict[str, Any]], now_ms: int) -> SyntheticPrice:
        ok_results = [r for r in results if r.get("ok") and r.get("price", 0) > 0]
        prices = [float(r["price"]) for r in ok_results]
        raw = {r["exchange"]: float(r["price"]) for r in results}
        raw_ok = {r["exchange"]: bool(r.get("ok")) for r in results}

        n_ok = len(prices)
        if n_ok == 0:
            snap = SyntheticPrice(
                timestamp_ms=now_ms,
                median_price=0.0, trimmed_median=0.0, mean_price=0.0,
                n_exchanges=len(results), n_ok=0,
                spread_bps=0.0, stddev_bps=0.0,
                raw_prices=raw, raw_ok=raw_ok,
            )
            self._last = snap
            return snap

        prices_sorted = sorted(prices)
        median = statistics.median(prices_sorted)
        # Trimmed median: drop highest and lowest if we have 5+, else just median
        if n_ok >= 5:
            trimmed_median = statistics.median(prices_sorted[1:-1])
        else:
            trimmed_median = median
        mean = statistics.fmean(prices_sorted)
        spread = (prices_sorted[-1] - prices_sorted[0]) / median * 10_000 if median > 0 else 0
        stddev = (statistics.stdev(prices_sorted) / median * 10_000) if (n_ok >= 2 and median > 0) else 0

        snap = SyntheticPrice(
            timestamp_ms=now_ms,
            median_price=float(median),
            trimmed_median=float(trimmed_median),
            mean_price=float(mean),
            n_exchanges=len(results),
            n_ok=n_ok,
            spread_bps=float(spread),
            stddev_bps=float(stddev),
            raw_prices=raw, raw_ok=raw_ok,
        )
        self._last = snap
        return snap

    @property
    def last(self) -> SyntheticPrice | None:
        return self._last


# Singleton for the live pipeline
_aggregator: SyntheticAggregator | None = None


def get_aggregator() -> SyntheticAggregator:
    global _aggregator
    if _aggregator is None:
        _aggregator = SyntheticAggregator()
    return _aggregator


async def _demo() -> None:
    agg = SyntheticAggregator()
    snap = await agg.fetch()
    print(f"Synthetic CL BTC/USD: ${snap.median_price:,.2f}")
    print(f"  Trimmed median:  ${snap.trimmed_median:,.2f}")
    print(f"  Mean:            ${snap.mean_price:,.2f}")
    print(f"  Sources OK:      {snap.n_ok}/{snap.n_exchanges}")
    print(f"  Spread:          {snap.spread_bps:.1f} bps")
    print(f"  StdDev:          {snap.stddev_bps:.1f} bps")
    print(f"  Raw prices:")
    for ex, price in snap.raw_prices.items():
        ok = "OK " if snap.raw_ok.get(ex) else "ERR"
        print(f"    [{ok}] {ex:>10s}: ${price:,.2f}")


if __name__ == "__main__":
    asyncio.run(_demo())
