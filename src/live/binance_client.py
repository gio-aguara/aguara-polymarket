"""Binance WebSocket client for streaming live BTC/ETH/SOL/XRP prices.

Streams sub-second `@aggTrade` updates from Binance public market data.
No API key required.

The PriceBuffer maintains both:
- 1m klines (legacy, for compatibility with the offline-trained model)
- 1s tick buffer (new, for sub-second features and live execution edge)

Endpoint: wss://stream.binance.com:9443/stream?streams=btcusdt@aggTrade/...
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Callable

import websockets

logger = logging.getLogger(__name__)

SYMBOLS = {
    "btc": "btcusdt",
    "eth": "ethusdt",
    "sol": "solusdt",
    "xrp": "xrpusdt",
}

WS_BASE = "wss://stream.binance.com:9443/stream"
REST_KLINE = "https://api.binance.com/api/v3/klines"


@dataclass
class Kline:
    timestamp_ms: int
    open: float
    high: float
    low: float
    close: float
    volume: float

    @property
    def timestamp_s(self) -> int:
        return self.timestamp_ms // 1000


@dataclass
class TickPrice:
    """One sub-second price observation from a trade."""
    timestamp_ms: int
    price: float
    qty: float

    @property
    def timestamp_s(self) -> float:
        return self.timestamp_ms / 1000.0


@dataclass
class PriceBuffer:
    """Rolling buffer of recent klines + sub-second ticks per coin.

    Both buffers are populated:
    - klines (1m): used by the offline-trained model features
    - ticks (sub-second): used for live execution features
    """
    max_size: int = 300  # ~5 hours of 1m klines
    tick_max_size: int = 7200  # ~2 hours of ticks if we get one per second

    _buffers: dict[str, deque] = field(default_factory=dict)
    _ticks: dict[str, deque] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def add(self, coin: str, kline: Kline) -> None:
        with self._lock:
            if coin not in self._buffers:
                self._buffers[coin] = deque(maxlen=self.max_size)
            self._buffers[coin].append(kline)

    def add_tick(self, coin: str, tick: TickPrice) -> None:
        with self._lock:
            if coin not in self._ticks:
                self._ticks[coin] = deque(maxlen=self.tick_max_size)
            self._ticks[coin].append(tick)

    def latest_tick_price(self, coin: str) -> float | None:
        ticks = self._ticks.get(coin)
        if not ticks:
            return None
        return ticks[-1].price

    def tick_at(self, coin: str, ts_seconds: float, tolerance_s: float = 1.5) -> float | None:
        """Return the closest tick price within tolerance_s of ts_seconds."""
        ticks = self._ticks.get(coin)
        if not ticks:
            return None
        # Walk backward (most recent first) — typical use case is recent timestamps
        best_price = None
        best_dt = float("inf")
        for t in reversed(ticks):
            dt = abs(t.timestamp_s - ts_seconds)
            if dt < best_dt:
                best_dt = dt
                best_price = t.price
            if t.timestamp_s < ts_seconds - tolerance_s:
                break
        return best_price if best_dt <= tolerance_s else None

    def tick_return(self, coin: str, start_ts: float, window_secs: float) -> float | None:
        """Return computed from tick prices over a window."""
        p_start = self.tick_at(coin, start_ts)
        p_end = self.tick_at(coin, start_ts + window_secs)
        if p_start is None or p_end is None or p_start == 0:
            return None
        return (p_end - p_start) / p_start

    def get_price_at(self, coin: str, ts_seconds: int) -> float | None:
        """Get close price of the candle containing ts_seconds."""
        buf = self._buffers.get(coin)
        if not buf:
            return None
        # Walk back to find the right candle
        for k in reversed(buf):
            if k.timestamp_s <= ts_seconds:
                return k.close
        return None

    def get_return(self, coin: str, start_ts: int, window_secs: int) -> float | None:
        p_start = self.get_price_at(coin, start_ts)
        p_end = self.get_price_at(coin, start_ts + window_secs)
        if p_start is None or p_end is None or p_start == 0:
            return None
        return (p_end - p_start) / p_start

    def get_realized_vol(self, coin: str, end_ts: int, lookback_secs: int) -> float | None:
        """Std of 1m close-to-close returns over lookback window."""
        buf = self._buffers.get(coin)
        if not buf or len(buf) < 5:
            return None
        start_ts = end_ts - lookback_secs
        closes = [k.close for k in buf if start_ts <= k.timestamp_s <= end_ts]
        if len(closes) < 5:
            return None
        rets = [(closes[i] - closes[i - 1]) / closes[i - 1] for i in range(1, len(closes))]
        if not rets:
            return None
        mean = sum(rets) / len(rets)
        var = sum((r - mean) ** 2 for r in rets) / len(rets)
        return var ** 0.5


class BinanceClient:
    """Streams 1m klines from Binance via WebSocket and maintains a PriceBuffer.

    Usage:
        client = BinanceClient()
        await client.start(coins=["btc", "eth", "sol", "xrp"])
        # buffer is now populated; access via client.prices

    Without auth keys; uses public market data only.
    """

    def __init__(self, buffer_size: int = 300) -> None:
        self.prices = PriceBuffer(max_size=buffer_size)
        self._ws_task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()
        self._on_kline_callback: Callable[[str, Kline], None] | None = None

    def on_kline(self, callback: Callable[[str, Kline], None]) -> None:
        self._on_kline_callback = callback

    async def start(self, coins: list[str]) -> None:
        """Bootstrap historical klines, then open the live WebSocket stream.

        Auto-reconnects on disconnect.
        """
        await self._bootstrap_history(coins)

        # Subscribe to BOTH @kline_1m (legacy) and @aggTrade (sub-second)
        streams = []
        for coin in coins:
            sym = SYMBOLS[coin]
            streams.append(f"{sym}@kline_1m")
            streams.append(f"{sym}@aggTrade")
        url = f"{WS_BASE}?streams={'/'.join(streams)}"

        backoff = 1.0
        while not self._stop_event.is_set():
            try:
                logger.info(f"Connecting to Binance WS ({len(coins)} coins, {len(streams)} streams)")
                async with websockets.connect(url, ping_interval=20, ping_timeout=10) as ws:
                    backoff = 1.0
                    logger.info("Binance WS connected")
                    while not self._stop_event.is_set():
                        try:
                            msg = await asyncio.wait_for(ws.recv(), timeout=30)
                        except asyncio.TimeoutError:
                            logger.warning("Binance WS recv timeout, reconnecting")
                            break
                        try:
                            data = json.loads(msg)
                            self._handle_message(data)
                        except (json.JSONDecodeError, KeyError) as e:
                            logger.debug(f"Bad WS message: {e}")
            except Exception as e:
                logger.warning(f"Binance WS error: {e}, reconnecting in {backoff:.1f}s")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30.0)

    async def stop(self) -> None:
        self._stop_event.set()
        if self._ws_task:
            await self._ws_task

    async def _bootstrap_history(self, coins: list[str]) -> None:
        """Load last N klines via REST to seed the buffer.

        TODO: Use httpx or aiohttp for async REST calls. For now, sync urllib.
        """
        import urllib.request
        for coin in coins:
            symbol = SYMBOLS[coin].upper()
            url = f"{REST_KLINE}?symbol={symbol}&interval=1m&limit=300"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "aguara/1.0"})
                resp = urllib.request.urlopen(req, timeout=10)
                data = json.loads(resp.read())
                for row in data:
                    kline = Kline(
                        timestamp_ms=int(row[0]),
                        open=float(row[1]),
                        high=float(row[2]),
                        low=float(row[3]),
                        close=float(row[4]),
                        volume=float(row[5]),
                    )
                    self.prices.add(coin, kline)
                logger.info(f"Bootstrapped {len(data)} klines for {coin}")
            except Exception as e:
                logger.error(f"Failed to bootstrap {coin}: {e}")

    def _handle_message(self, data: dict) -> None:
        """Parse a Binance combined-stream message (kline or aggTrade)."""
        stream = data.get("stream", "")
        payload = data.get("data", {})
        if not stream or not payload:
            return

        # Identify which coin this stream belongs to
        coin = None
        for c, sym in SYMBOLS.items():
            if stream.startswith(sym):
                coin = c
                break
        if coin is None:
            return

        event_type = payload.get("e")

        if event_type == "kline":
            k = payload.get("k", {})
            if not k.get("x"):  # Only process closed candles
                return
            kline = Kline(
                timestamp_ms=int(k["t"]),
                open=float(k["o"]), high=float(k["h"]),
                low=float(k["l"]), close=float(k["c"]),
                volume=float(k["v"]),
            )
            self.prices.add(coin, kline)
            if self._on_kline_callback:
                self._on_kline_callback(coin, kline)

        elif event_type == "aggTrade":
            tick = TickPrice(
                timestamp_ms=int(payload["T"]),
                price=float(payload["p"]),
                qty=float(payload["q"]),
            )
            self.prices.add_tick(coin, tick)
