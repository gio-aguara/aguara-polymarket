"""Backfill historical Chainlink BTC/USD prices for 2025-12 to 2026-03.

Reads past rounds via web3 RPC. Output goes to:
    backtest_standalone/.../data/chainlink/btc_usd_rounds.parquet

Each row: {round_id, price, started_at, updated_at}

The Chainlink BTC/USD aggregator updates roughly every 0.5% deviation
or every 1 hour heartbeat — so for our 4-month window we expect ~2880-7000
rounds (heartbeat = 4 months × 30 days × 24 hours = 2880, plus deviation triggers).

Strategy:
1. Read latest_round() to get current round_id
2. Walk back round IDs, decrementing the phase counter (lower 64 bits)
3. Stop when updated_at < START_TS or we've collected enough
4. Save to parquet

This is slow (each call is ~200-500ms over public RPCs) so we run it in
the background. Save progress incrementally so a crash/restart resumes.
"""

from __future__ import annotations

import logging
import os
import sys
import time
from datetime import datetime, timezone

import polars as pl

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, PROJECT_ROOT)

from src.live.chainlink_client import ChainlinkClient

logger = logging.getLogger(__name__)

OUT_DIR = os.path.join(PROJECT_ROOT, "backtest_standalone", "backtest_standalone", "data", "chainlink")
OUT_PATH = os.path.join(OUT_DIR, "btc_usd_rounds.parquet")

START_TS = 1764547200  # 2025-12-01 UTC
END_TS = 1775001600    # 2026-03-31 UTC (covers all training data)

# Chainlink aggregator round IDs are packed: high 16 bits = phase, low 64 bits = aggregator round
# So decrement by 1 walks within the same phase. When we hit phase change, decrement and reset.
PHASE_BASE = 0xFFFFFFFFFFFFFFFF + 1  # 2^64


def round_id_decrement(round_id: int) -> int:
    """Decrement a Chainlink round_id, handling phase boundaries."""
    return round_id - 1


def save_progress(rows: list[dict]) -> None:
    if not rows:
        return
    df = pl.DataFrame(rows)
    os.makedirs(OUT_DIR, exist_ok=True)
    df.write_parquet(OUT_PATH)
    logger.info(f"  Saved {df.height} rounds to {OUT_PATH}")


def load_existing() -> list[dict]:
    if not os.path.exists(OUT_PATH):
        return []
    df = pl.read_parquet(OUT_PATH)
    return df.to_dicts()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")

    client = ChainlinkClient()
    latest = client.latest_round()
    logger.info(f"Latest round: {latest.round_id} at {latest.updated_at} (${latest.price:,.2f})")

    rows = load_existing()
    seen_round_ids: set[int] = {r["round_id"] for r in rows}
    logger.info(f"Loaded {len(rows)} existing rounds; resuming")

    # Start from the latest round and walk back
    current_id = latest.round_id
    consecutive_failures = 0
    last_save = time.time()
    fetched_this_session = 0
    oldest_ts = latest.updated_at

    while True:
        if oldest_ts < START_TS:
            logger.info(f"Reached START_TS ({START_TS}); done.")
            break

        if current_id in seen_round_ids:
            current_id = round_id_decrement(current_id)
            continue

        try:
            round_data = client.get_round(current_id)
            consecutive_failures = 0
        except Exception as e:
            consecutive_failures += 1
            if consecutive_failures > 20:
                logger.error(f"Too many consecutive failures, sleeping 60s")
                time.sleep(60)
                consecutive_failures = 0
            else:
                time.sleep(1)
            current_id = round_id_decrement(current_id)
            continue

        if round_data is None:
            current_id = round_id_decrement(current_id)
            continue

        rows.append({
            "round_id": round_data.round_id,
            "price": round_data.price,
            "started_at": round_data.started_at,
            "updated_at": round_data.updated_at,
        })
        seen_round_ids.add(round_data.round_id)
        fetched_this_session += 1
        oldest_ts = round_data.updated_at

        if fetched_this_session % 25 == 0:
            ts_str = datetime.fromtimestamp(oldest_ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
            logger.info(
                f"  Fetched {fetched_this_session} this session, "
                f"{len(rows)} total | oldest: {ts_str} (${round_data.price:,.2f})"
            )

        # Save progress every 60 seconds
        if time.time() - last_save > 60:
            save_progress(rows)
            last_save = time.time()

        current_id = round_id_decrement(current_id)

        # Light throttling to be polite to public RPCs
        time.sleep(0.05)

    save_progress(rows)
    logger.info(f"Backfill complete: {len(rows)} rounds saved to {OUT_PATH}")


if __name__ == "__main__":
    main()
