"""Market session manager — tracks live markets through their lifecycle.

A market session is a single Polymarket binary market from open to close.
We need to:
1. Detect new markets opening (e.g. every 5 min for 5m markets)
2. Buffer the first 60 seconds of trades + quotes
3. At t=60, compute features and trigger a bet decision
4. Track resolution and compute realized PnL
5. Feed outcome to online learners (bandit, Kelly, drift)
"""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from src.live.polymarket_client import Market, Quote, Trade

logger = logging.getLogger(__name__)

ENTRY_WINDOW_SECS = 60


class SessionState(Enum):
    OPENING = "opening"        # market just detected, before first trade
    ENTRY_WINDOW = "entry"     # within first 60s
    DECISION_PENDING = "decide"  # 60s elapsed, computing features + decision
    BETTED = "betted"          # bet placed, waiting for resolution
    SKIPPED = "skipped"        # decision was to skip
    RESOLVED = "resolved"      # market closed, outcome known
    EXPIRED = "expired"        # missed entry window or stale


@dataclass
class MarketSession:
    market: Market
    state: SessionState = SessionState.OPENING
    trades: list[Trade] = field(default_factory=list)
    quotes: list[Quote] = field(default_factory=list)
    start_wall_ms: int = 0  # when WE first saw this market

    # Decision artifacts
    features: dict[str, Any] | None = None
    predicted_prob: float | None = None
    bet_stake: float | None = None
    bet_token_id: str | None = None
    bet_order_id: str | None = None

    # Resolution
    fav_won: bool | None = None
    realized_pnl: float | None = None

    def __post_init__(self) -> None:
        if self.start_wall_ms == 0:
            self.start_wall_ms = int(time.time() * 1000)

    def add_trade(self, trade: Trade) -> None:
        if self.state in (SessionState.OPENING, SessionState.ENTRY_WINDOW):
            self.trades.append(trade)
            if self.state == SessionState.OPENING:
                self.state = SessionState.ENTRY_WINDOW

    def add_quote(self, quote: Quote) -> None:
        if self.state in (SessionState.OPENING, SessionState.ENTRY_WINDOW):
            self.quotes.append(quote)

    def entry_window_elapsed(self, now_ms: int) -> bool:
        market_start_ms = self.market.start_ts * 1000
        return now_ms >= market_start_ms + ENTRY_WINDOW_SECS * 1000

    def market_closed(self, now_ms: int) -> bool:
        return now_ms >= self.market.end_ts * 1000


class MarketSessionManager:
    """Tracks all in-flight markets and dispatches lifecycle events."""

    def __init__(self) -> None:
        self.sessions: dict[str, MarketSession] = {}  # slug → session

    def add_market(self, market: Market) -> MarketSession:
        if market.slug in self.sessions:
            return self.sessions[market.slug]
        session = MarketSession(market=market)
        self.sessions[market.slug] = session
        logger.info(f"New market session: {market.slug} ({market.coin}/{market.duration})")
        return session

    def on_quote(self, quote: Quote) -> None:
        session = self._find_by_slug(quote.market_slug)
        if session:
            session.add_quote(quote)

    def on_trade(self, trade: Trade) -> None:
        session = self._find_by_slug(trade.market_slug)
        if session:
            session.add_trade(trade)

    def get_decision_ready(self, now_ms: int | None = None) -> list[MarketSession]:
        """Return sessions whose entry window just elapsed and need a decision."""
        now_ms = now_ms or int(time.time() * 1000)
        ready = []
        for session in self.sessions.values():
            if session.state == SessionState.ENTRY_WINDOW and session.entry_window_elapsed(now_ms):
                session.state = SessionState.DECISION_PENDING
                ready.append(session)
        return ready

    def get_resolved(self, now_ms: int | None = None) -> list[MarketSession]:
        """Return sessions whose market just closed and need outcome processing.

        DOES NOT change state — the caller (resolve_market) is responsible for
        setting state to RESOLVED only if the resolution actually succeeded.
        Otherwise we'd lose track of bets where Polymarket hasn't propagated
        the closure yet.
        """
        now_ms = now_ms or int(time.time() * 1000)
        resolved = []
        for session in self.sessions.values():
            if session.state == SessionState.BETTED and session.market_closed(now_ms):
                resolved.append(session)
        return resolved

    def cleanup(self, now_ms: int | None = None, max_age_secs: int = 3600) -> int:
        """Remove sessions older than max_age. Returns count removed."""
        now_ms = now_ms or int(time.time() * 1000)
        cutoff = now_ms - max_age_secs * 1000
        to_remove = [
            slug for slug, s in self.sessions.items()
            if s.start_wall_ms < cutoff and s.state in (SessionState.RESOLVED, SessionState.SKIPPED, SessionState.EXPIRED)
        ]
        for slug in to_remove:
            del self.sessions[slug]
        return len(to_remove)

    def _find_by_slug(self, slug: str) -> MarketSession | None:
        return self.sessions.get(slug)

    def stats(self) -> dict[str, int]:
        counts = defaultdict(int)
        for s in self.sessions.values():
            counts[s.state.value] += 1
        return dict(counts)
