"""Polymarket client for market discovery, quotes, trades, and order placement.

Two APIs:
- Gamma API (https://gamma-api.polymarket.com): market metadata, slugs, conditions
- CLOB API (https://clob.polymarket.com): orderbook, trades, order placement

The high-frequency BTC up/down markets follow the slug pattern:
    btc-updown-{duration}-{unix_ts}
where unix_ts is the start time and is a multiple of 300 (5m) or 900 (15m).
These are NOT returned by default Gamma listings — must be fetched by exact slug
or enumerated by predicting upcoming timestamps.

For order placement we'd need py-clob-client + a funded wallet.
For data streaming we'd use the WebSocket at wss://ws-subscriptions-clob.polymarket.com/ws/
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable

import httpx

logger = logging.getLogger(__name__)

GAMMA_BASE = "https://gamma-api.polymarket.com"
CLOB_BASE = "https://clob.polymarket.com"
DATA_API_BASE = "https://data-api.polymarket.com"
CLOB_WS = "wss://ws-subscriptions-clob.polymarket.com/ws/market"

DURATION_SECS = {"5m": 300, "15m": 900}


@dataclass
class Market:
    slug: str
    condition_id: str
    question: str
    coin: str  # btc / eth / sol / xrp
    duration: str  # "5m" / "15m"
    start_ts: int  # market start (unix seconds)
    end_ts: int
    up_token_id: str  # asset_id for "Up" outcome
    down_token_id: str
    up_price: float | None = None  # current "Up" outcome price (0..1)
    down_price: float | None = None  # current "Down" outcome price
    closed: bool = False
    strike_price: float | None = None  # BTC strike if available


@dataclass
class Quote:
    market_slug: str
    timestamp_ms: int
    side: str  # "Up" or "Down"
    bid_price: float | None
    bid_size: float | None
    ask_price: float | None
    ask_size: float | None


@dataclass
class Trade:
    market_slug: str
    timestamp_ms: int
    side: str
    price: float
    size: float
    aggressor: str  # "buy" or "sell"


class PolymarketClient:
    """Polymarket data client (read) + order placement scaffold.

    Market discovery uses slug enumeration: high-frequency markets follow
    the pattern btc-updown-{5m,15m}-{unix_ts} and aren't returned by the
    default Gamma listings, so we predict timestamps and fetch by exact slug.

    For order placement, swap in py-clob-client and add wallet auth.
    """

    def __init__(self, http_timeout: float = 10.0) -> None:
        self._on_quote: Callable[[Quote], None] | None = None
        self._on_trade: Callable[[Trade], None] | None = None
        self._stop_event = asyncio.Event()
        self._http = httpx.Client(timeout=http_timeout)
        self._http_async = httpx.AsyncClient(timeout=http_timeout)

    def on_quote(self, cb: Callable[[Quote], None]) -> None:
        self._on_quote = cb

    def on_trade(self, cb: Callable[[Trade], None]) -> None:
        self._on_trade = cb

    def close(self) -> None:
        self._http.close()

    # ── Market discovery (Gamma API) ───────────────────────────────────────

    def list_active_markets(
        self,
        coins: list[str] | None = None,
        durations: list[str] | None = None,
        lookback_slots: int = 2,
        lookahead_slots: int = 12,
    ) -> list[Market]:
        """Fetch currently-open binary markets via slug enumeration.

        Predicts upcoming market start_ts values for each (coin, duration)
        and queries the Gamma API for each one. Returns markets that exist
        and are not yet closed.
        """
        coins = coins or ["btc"]
        durations = durations or ["5m", "15m"]
        now = int(time.time())

        markets: list[Market] = []
        for coin in coins:
            for duration in durations:
                if duration not in DURATION_SECS:
                    continue
                period = DURATION_SECS[duration]
                base = (now // period) * period
                slots = [
                    base + i * period
                    for i in range(-lookback_slots, lookahead_slots + 1)
                ]
                for ts in slots:
                    market = self._fetch_market_by_slug(f"{coin}-updown-{duration}-{ts}")
                    if market and not market.closed:
                        markets.append(market)
        return markets

    def _fetch_market_by_slug(self, slug: str) -> Market | None:
        """Fetch a single market by its event slug. Returns None if not found."""
        try:
            r = self._http.get(f"{GAMMA_BASE}/events", params={"slug": slug})
            if r.status_code != 200:
                return None
            data = r.json()
            if not data or not isinstance(data, list):
                return None
            event = data[0]
        except Exception as e:
            logger.warning(f"Failed to fetch {slug}: {e}")
            return None

        return self._parse_event(event)

    @staticmethod
    def _parse_event(event: dict) -> Market | None:
        """Convert a Gamma event response to a Market dataclass."""
        markets = event.get("markets", [])
        if not markets:
            return None
        m = markets[0]

        slug = event.get("slug", "")
        coin, duration = PolymarketClient._parse_slug(slug)
        start_ts = PolymarketClient._extract_timestamp(slug)

        # Parse end timestamp
        end_iso = m.get("endDate") or event.get("endDate")
        end_ts = 0
        if end_iso:
            try:
                end_ts = int(datetime.fromisoformat(end_iso.replace("Z", "+00:00")).timestamp())
            except ValueError:
                end_ts = 0

        # Parse clobTokenIds (can be list or JSON string)
        clob_token_ids = m.get("clobTokenIds")
        if isinstance(clob_token_ids, str):
            try:
                clob_token_ids = json.loads(clob_token_ids)
            except json.JSONDecodeError:
                clob_token_ids = []
        
        if not clob_token_ids or len(clob_token_ids) < 2:
            # Fallback to clobTokenId if available (for some markets)
            single_id = m.get("clobTokenId")
            if single_id:
                clob_token_ids = [single_id, ""]
            else:
                return None

        # Parse outcomePrices (can be list or JSON string)
        outcome_prices = m.get("outcomePrices")
        if isinstance(outcome_prices, str):
            try:
                outcome_prices = json.loads(outcome_prices)
            except json.JSONDecodeError:
                outcome_prices = []
        
        up_price = None
        down_price = None
        if outcome_prices:
            try:
                up_price = float(outcome_prices[0])
                if len(outcome_prices) > 1:
                    down_price = float(outcome_prices[1])
            except (ValueError, TypeError, IndexError):
                pass

        return Market(
            slug=slug,
            condition_id=m.get("conditionId", ""),
            question=m.get("question", ""),
            coin=coin,
            duration=duration,
            start_ts=start_ts,
            end_ts=end_ts,
            up_token_id=str(clob_token_ids[0]),
            down_token_id=str(clob_token_ids[1]),
            up_price=up_price,
            down_price=down_price,
            closed=bool(m.get("closed", event.get("closed", False))),
        )

    @staticmethod
    def _parse_slug(slug: str) -> tuple[str, str]:
        """Parse 'btc-updown-5m-1770859500' → ('btc', '5m')."""
        parts = slug.split("-")
        if len(parts) >= 4:
            return parts[0], parts[2]
        return "", ""

    @staticmethod
    def _extract_timestamp(slug: str) -> int:
        import re
        m = re.search(r"(\d{10})", slug)
        return int(m.group(1)) if m else 0

    # ── Orderbook snapshot via CLOB REST ───────────────────────────────────

    def get_orderbook(self, token_id: str) -> dict | None:
        """Fetch top-of-book and depth for a CLOB token via REST.

        Returns dict with bids, asks (each a list of {price, size} dicts).
        """
        try:
            r = self._http.get(f"{CLOB_BASE}/book", params={"token_id": token_id})
            if r.status_code == 200:
                return r.json()
        except Exception as e:
            logger.warning(f"Failed to fetch book for {token_id}: {e}")
        return None

    # ── Trade history via Data API ─────────────────────────────────────────

    def get_trades(
        self,
        condition_id: str,
        limit: int = 500,
    ) -> list[Trade]:
        """Fetch recent trades for a market via the Polymarket data API.

        Returns a list of Trade dataclasses, sorted by timestamp ascending.
        """
        try:
            r = self._http.get(
                f"{DATA_API_BASE}/trades",
                params={"market": condition_id, "limit": limit},
            )
            if r.status_code != 200:
                return []
            raw = r.json()
        except Exception as e:
            logger.warning(f"Failed to fetch trades for {condition_id}: {e}")
            return []

        trades: list[Trade] = []
        for t in raw:
            try:
                ts_ms = int(t["timestamp"]) * 1000
                trades.append(Trade(
                    market_slug=t.get("slug", ""),
                    timestamp_ms=ts_ms,
                    side=t.get("outcome", "Up"),
                    price=float(t["price"]),
                    size=float(t["size"]),
                    aggressor=t.get("side", "BUY").lower(),
                ))
            except (KeyError, ValueError, TypeError):
                continue

        trades.sort(key=lambda t: t.timestamp_ms)
        return trades

    # ── Live data streaming (CLOB WebSocket) ───────────────────────────────

    async def stream_market(self, asset_ids: list[str]) -> None:
        """Subscribe to live quote/trade updates for the given asset_ids.

        TODO: Implement real WebSocket subscription. The CLOB WS protocol:
        1. Connect to wss://ws-subscriptions-clob.polymarket.com/ws/market
        2. Send subscribe message: {"type": "MARKET", "assets_ids": [...]}
        3. Receive book/trade events; parse and dispatch via callbacks
        """
        logger.info(f"Would subscribe to {len(asset_ids)} asset_ids")

        # Sketch:
        # async with websockets.connect(CLOB_WS) as ws:
        #     await ws.send(json.dumps({"type": "MARKET", "assets_ids": asset_ids}))
        #     while not self._stop_event.is_set():
        #         msg = json.loads(await ws.recv())
        #         self._handle_message(msg)

    def _handle_message(self, msg: dict) -> None:
        msg_type = msg.get("event_type")
        if msg_type == "book":
            # Orderbook snapshot or update
            quote = self._parse_book_message(msg)
            if quote and self._on_quote:
                self._on_quote(quote)
        elif msg_type == "last_trade_price":
            trade = self._parse_trade_message(msg)
            if trade and self._on_trade:
                self._on_trade(trade)

    @staticmethod
    def _parse_book_message(msg: dict) -> Quote | None:
        # Polymarket CLOB book messages have bids and asks arrays
        # Top of book: bids[0] (highest), asks[0] (lowest)
        try:
            bids = msg.get("bids", [])
            asks = msg.get("asks", [])
            return Quote(
                market_slug=msg.get("market", ""),
                timestamp_ms=int(msg.get("timestamp", 0)),
                side=msg.get("side", "Up"),
                bid_price=float(bids[0]["price"]) if bids else None,
                bid_size=float(bids[0]["size"]) if bids else None,
                ask_price=float(asks[0]["price"]) if asks else None,
                ask_size=float(asks[0]["size"]) if asks else None,
            )
        except (KeyError, IndexError, ValueError, TypeError):
            return None

    @staticmethod
    def _parse_trade_message(msg: dict) -> Trade | None:
        try:
            return Trade(
                market_slug=msg.get("market", ""),
                timestamp_ms=int(msg.get("timestamp", 0)),
                side=msg.get("side", "Up"),
                price=float(msg.get("price", 0)),
                size=float(msg.get("size", 0)),
                aggressor=msg.get("aggressor", "buy"),
            )
        except (ValueError, TypeError):
            return None

    # ── Order placement (stub) ─────────────────────────────────────────────

    def place_market_order(
        self,
        token_id: str,
        side: str,  # "BUY" or "SELL"
        size_usd: float,
        max_slippage_bps: int = 100,
    ) -> dict:
        """Place a market order on Polymarket CLOB.

        TODO: Wire to py-clob-client. Requires:
        - Funded wallet (USDC on Polygon)
        - py-clob-client.ClobClient instance with credentials
        - Sign + submit the order

        Returns dict with order_id, filled_size, avg_price, status.
        """
        raise NotImplementedError(
            "Order placement requires py-clob-client + funded wallet. "
            "Set up credentials in src/live/credentials.py and implement here."
        )

    def get_position(self, token_id: str) -> float:
        """Return current position size (shares) for a token."""
        raise NotImplementedError("Connect to wallet/portfolio tracking")
