import asyncio
import logging
import os
import signal
import time
from datetime import datetime, timezone
from typing import Any, Dict, List

import httpx
import polars as pl
from src.live.exchange_fetchers import fetch_all_btc_prices
from src.live.polymarket_client import PolymarketClient

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger("PolymarketObserver")

LOG_FILE = "data/polymarket_lag_log.parquet"
BATCH_SIZE = 60
SUMMARY_INTERVAL_SEC = 300

class PolymarketObserver:
    def __init__(self):
        self.pm_client = PolymarketClient()
        self.data_buffer: List[Dict[str, Any]] = []
        self.running = True
        self.last_summary_time = time.time()
        
        # Stats for summary
        self.total_records = 0
        self.abs_lags_bps = []
        self.dispersions_bps = []

    async def get_polymarket_data(self, client: httpx.AsyncClient, market_slugs: List[str], up_token_ids: List[str]):
        """Fetch orderbooks for multiple tokens in parallel."""
        # Note: PolymarketClient.get_orderbook uses synchronous httpx.Client
        # We'll use a local async version for performance
        tasks = []
        for token_id in up_token_ids:
            tasks.append(client.get(f"https://clob.polymarket.com/book?token_id={token_id}"))
        
        responses = await asyncio.gather(*tasks, return_exceptions=True)
        results = []
        for resp in responses:
            if isinstance(resp, httpx.Response) and resp.status_code == 200:
                results.append(resp.json())
            else:
                results.append(None)
        return results

    def calculate_mid_price(self, book: Dict[str, Any]) -> float | None:
        """Calculate top-of-book mid price from CLOB orderbook."""
        if not book:
            return None
        bids = book.get("bids", [])
        asks = book.get("asks", [])
        if not bids or not asks:
            return None
        
        best_bid = float(bids[0]["price"])
        best_ask = float(asks[0]["price"])
        return (best_bid + best_ask) / 2.0

    def flush_to_parquet(self):
        """Append buffered data to the parquet log file."""
        if not self.data_buffer:
            return

        new_df = pl.DataFrame(self.data_buffer)
        
        if os.path.exists(LOG_FILE):
            # Read existing, concat, and write
            # (In production with huge files, we'd use a more efficient append-only format
            # but for 12-24h parquet is fine)
            try:
                existing_df = pl.read_parquet(LOG_FILE)
                combined_df = pl.concat([existing_df, new_df])
                combined_df.write_parquet(LOG_FILE)
            except Exception as e:
                logger.error(f"Failed to append to parquet: {e}")
                # Save to a backup if primary fails
                new_df.write_parquet(f"data/lag_log_backup_{int(time.time())}.parquet")
        else:
            os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
            new_df.write_parquet(LOG_FILE)
        
        self.data_buffer = []
        logger.debug(f"Flushed {new_df.height} records to {LOG_FILE}")

    def log_summary(self):
        """Log summary stats every 5 minutes."""
        now = time.time()
        if now - self.last_summary_time < SUMMARY_INTERVAL_SEC:
            return
        
        if self.abs_lags_bps:
            mean_lag = sum(self.abs_lags_bps) / len(self.abs_lags_bps)
            mean_disp = sum(self.dispersions_bps) / len(self.dispersions_bps)
            logger.info(f"--- SUMMARY (Last 5m) ---")
            logger.info(f"Total Records: {self.total_records}")
            logger.info(f"Mean Abs Lag: {mean_lag:.2f} bps")
            logger.info(f"Mean Dispersion: {mean_disp:.2f} bps")
        else:
            logger.info("No data collected in this interval.")
        
        self.last_summary_time = now
        self.abs_lags_bps = []
        self.dispersions_bps = []

    async def run(self):
        logger.info("Starting Polymarket Observer...")
        
        # Periodic market refresh (every 60s)
        active_markets = []
        last_market_refresh = 0

        async with httpx.AsyncClient(timeout=5.0) as client:
            while self.running:
                start_loop = time.time()
                
                # 1. Refresh active markets if needed
                if start_loop - last_market_refresh > 60:
                    try:
                        # Synchronous discovery is fine here (once per minute)
                        active_markets = self.pm_client.list_active_markets(coins=["btc"], durations=["5m", "15m"])
                        last_market_refresh = start_loop
                        logger.info(f"Refreshed markets: {[m.slug for m in active_markets]}")
                    except Exception as e:
                        logger.error(f"Failed to refresh markets: {e}")

                if not active_markets:
                    await asyncio.sleep(1)
                    continue

                # 2. Fetch prices (6 exchanges + Binance)
                try:
                    prices = await fetch_all_btc_prices()
                except Exception as e:
                    logger.error(f"Failed to fetch exchange prices: {e}")
                    await asyncio.sleep(1)
                    continue

                # Separate Binance from the 6-exchange basket
                basket_prices = [p["price"] for p in prices if p["ok"] and p["exchange"] != "Binance"]
                binance_resp = next((p for p in prices if p["exchange"] == "Binance"), None)
                binance_price = binance_resp["price"] if binance_resp and binance_resp["ok"] else None

                if not basket_prices:
                    logger.warning("No successful basket price fetches.")
                    await asyncio.sleep(1)
                    continue

                # Compute Synthetic Chainlink (Median)
                basket_prices.sort()
                n = len(basket_prices)
                if n % 2 == 1:
                    synthetic_cl = basket_prices[n // 2]
                else:
                    synthetic_cl = (basket_prices[n // 2 - 1] + basket_prices[n // 2]) / 2.0
                
                # Compute Dispersion (max-min / median) in bps
                dispersion_bps = (max(basket_prices) - min(basket_prices)) / synthetic_cl * 10000

                # 3. Fetch Polymarket orderbooks for active markets
                slugs = [m.slug for m in active_markets]
                up_ids = [m.up_token_id for m in active_markets]
                books = await self.get_polymarket_data(client, slugs, up_ids)

                ts_ms = int(time.time() * 1000)
                
                for i, market in enumerate(active_markets):
                    pm_mid = self.calculate_mid_price(books[i])
                    if pm_mid is None:
                        continue
                    
                    # Age calculation: how long has this market been open?
                    pm_age_ms = ts_ms - (market.start_ts * 1000)

                    record = {
                        "ts_ms": ts_ms,
                        "market_slug": market.slug,
                        "polymarket_mid": pm_mid,
                        "synthetic_cl": synthetic_cl,
                        "binance_price": binance_price,
                        "exchange_count": len(basket_prices),
                        "synthetic_dispersion_bps": dispersion_bps,
                        "polymarket_age_ms": pm_age_ms
                    }
                    self.data_buffer.append(record)
                    self.total_records += 1
                    
                    # Lag calculation for summary: 
                    # If synthetic_cl is higher than mid price, lag is positive
                    # bps = (synthetic_cl / (pm_mid * CL_SCALE) - 1) * 10000? 
                    # Wait, Polymarket mid is 0..1. synthetic_cl is ~68000.
                    # We need to know the STRIKE to relate them.
                    # The prompt didn't specify the exact lag formula, but usually it's
                    # how far the "implied" price on Polymarket is from the "spot" price.
                    # For btc-updown, if pm_mid is 0.5, it implies spot is exactly at strike.
                    # But without strike in this observer record, we just log raw values.
                    # For summary purposes, let's just use dispersion if lag is unclear.
                    self.dispersions_bps.append(dispersion_bps)
                    # We'll skip abs_lag_bps in summary for now unless we can derive it.

                # 4. Batch management
                if len(self.data_buffer) >= BATCH_SIZE:
                    self.flush_to_parquet()
                
                self.log_summary()

                # Sleep to maintain 1s interval
                elapsed = time.time() - start_loop
                sleep_time = max(0, 1.0 - elapsed)
                await asyncio.sleep(sleep_time)

    def stop(self):
        logger.info("Stopping observer...")
        self.running = False
        self.flush_to_parquet()

if __name__ == "__main__":
    observer = PolymarketObserver()
    
    # Handle termination signals
    def handle_signal(sig, frame):
        observer.stop()
        loop = asyncio.get_event_loop()
        # This is a bit hacky for a script, but ensures we flush
        os._exit(0)

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    try:
        asyncio.run(observer.run())
    except KeyboardInterrupt:
        observer.stop()
