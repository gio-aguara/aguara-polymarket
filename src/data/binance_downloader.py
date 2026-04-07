"""Download 1-minute klines from Binance for BTC, ETH, SOL, XRP.

Saves to data/binance/ as parquet files, one per symbol.
Covers 2025-12-01 to 2026-03-31 (matching Polymarket data range).
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from datetime import datetime, timezone

import polars as pl

SYMBOLS = {
    "btc": "BTCUSDT",
    "eth": "ETHUSDT",
    "sol": "SOLUSDT",
    "xrp": "XRPUSDT",
}

# Time range matching our Polymarket data
START_TS = 1764547200  # 2025-12-01 00:00 UTC
END_TS = 1775001600    # 2026-03-31 24:00 UTC

BINANCE_URL = "https://api.binance.com/api/v3/klines"
LIMIT = 1000  # max per request


def fetch_klines(symbol: str, start_ms: int, end_ms: int) -> list[list]:
    """Fetch up to 1000 1m klines from Binance."""
    url = (
        f"{BINANCE_URL}?symbol={symbol}&interval=1m"
        f"&startTime={start_ms}&endTime={end_ms}&limit={LIMIT}"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "aguara/1.0"})
    resp = urllib.request.urlopen(req, timeout=30)
    return json.loads(resp.read())


def download_symbol(coin: str, output_dir: str) -> pl.DataFrame:
    """Download all 1m klines for a symbol, paginating as needed."""
    symbol = SYMBOLS[coin]
    all_rows = []
    current_start = START_TS * 1000  # ms
    end_ms = END_TS * 1000

    print(f"  Downloading {symbol}...", end="", flush=True)
    requests_made = 0

    while current_start < end_ms:
        data = fetch_klines(symbol, current_start, end_ms)
        if not data:
            break

        for row in data:
            all_rows.append({
                "open_time_ms": int(row[0]),
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]),
                "close_time_ms": int(row[6]),
                "quote_volume": float(row[7]),
                "trades": int(row[8]),
                "taker_buy_volume": float(row[9]),
                "taker_buy_quote_volume": float(row[10]),
            })

        # Move start to after last candle
        current_start = int(data[-1][0]) + 60000  # +1 minute
        requests_made += 1

        if requests_made % 10 == 0:
            print(f" {len(all_rows):,}", end="", flush=True)

        # Rate limit: 1200 req/min, be conservative
        if requests_made % 5 == 0:
            time.sleep(0.5)

    print(f" done ({len(all_rows):,} candles, {requests_made} requests)")

    df = pl.DataFrame(all_rows)
    df = df.with_columns(
        (pl.col("open_time_ms") / 1000).cast(pl.Int64).alias("timestamp_s"),
        pl.lit(coin).alias("coin"),
    )

    # Save
    path = os.path.join(output_dir, f"{coin}_1m_klines.parquet")
    df.write_parquet(path)
    print(f"  Saved to {path} ({df.height:,} rows)")

    return df


def download_all(output_dir: str | None = None) -> dict[str, pl.DataFrame]:
    """Download klines for all coins."""
    if output_dir is None:
        output_dir = os.path.join(
            os.path.dirname(__file__), "..", "..",
            "backtest_standalone", "backtest_standalone", "data", "binance"
        )
    os.makedirs(output_dir, exist_ok=True)

    print(f"Downloading Binance 1m klines")
    print(f"  Range: {datetime.fromtimestamp(START_TS, tz=timezone.utc)} "
          f"to {datetime.fromtimestamp(END_TS, tz=timezone.utc)}")
    print(f"  Output: {output_dir}")

    results = {}
    for coin in SYMBOLS:
        results[coin] = download_symbol(coin, output_dir)

    return results


if __name__ == "__main__":
    download_all()
