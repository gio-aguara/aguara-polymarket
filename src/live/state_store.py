"""Persistent state store for live trading.

Saves bet history, online learner state, and audit log to SQLite.
Reload on restart so the bandit/Kelly state survives crashes.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)


SCHEMA = """
CREATE TABLE IF NOT EXISTS bets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp_ms INTEGER NOT NULL,
    market_slug TEXT NOT NULL,
    coin TEXT NOT NULL,
    duration TEXT NOT NULL,
    predicted_prob REAL NOT NULL,
    market_price REAL NOT NULL,
    stake REAL NOT NULL,
    side TEXT NOT NULL,
    order_id TEXT,
    status TEXT NOT NULL,  -- pending, filled, cancelled, resolved
    fav_won INTEGER,
    realized_pnl REAL,
    features_json TEXT
);

CREATE TABLE IF NOT EXISTS learner_state (
    component TEXT PRIMARY KEY,
    state_json TEXT NOT NULL,
    updated_at_ms INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp_ms INTEGER NOT NULL,
    level TEXT NOT NULL,
    event TEXT NOT NULL,
    payload_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_bets_status ON bets(status);
CREATE INDEX IF NOT EXISTS idx_bets_market ON bets(market_slug);
"""


class StateStore:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        for stmt in SCHEMA.strip().split(";"):
            stmt = stmt.strip()
            if stmt:
                self._conn.execute(stmt)
        self._conn.commit()

    # ── Bets ───────────────────────────────────────────────────────────────

    def record_bet(
        self,
        market_slug: str,
        coin: str,
        duration: str,
        predicted_prob: float,
        market_price: float,
        stake: float,
        side: str,
        features: dict | None = None,
    ) -> int:
        cursor = self._conn.execute(
            """
            INSERT INTO bets (timestamp_ms, market_slug, coin, duration, predicted_prob,
                              market_price, stake, side, status, features_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
            """,
            (
                int(datetime.now(timezone.utc).timestamp() * 1000),
                market_slug, coin, duration, predicted_prob, market_price,
                stake, side, json.dumps(features or {}),
            ),
        )
        self._conn.commit()
        return cursor.lastrowid

    def update_bet_status(
        self,
        bet_id: int,
        status: str,
        order_id: str | None = None,
    ) -> None:
        self._conn.execute(
            "UPDATE bets SET status = ?, order_id = COALESCE(?, order_id) WHERE id = ?",
            (status, order_id, bet_id),
        )
        self._conn.commit()

    def resolve_bet(
        self,
        bet_id: int,
        fav_won: bool,
        realized_pnl: float,
        exit_features: dict | None = None,
    ) -> None:
        """Mark a bet resolved and merge exit-time features into features_json."""
        if exit_features:
            # Read existing features, merge in exit values, write back
            row = self._conn.execute(
                "SELECT features_json FROM bets WHERE id = ?", (bet_id,),
            ).fetchone()
            existing = {}
            if row and row["features_json"]:
                try:
                    existing = json.loads(row["features_json"])
                except json.JSONDecodeError:
                    pass
            existing.update(exit_features)
            self._conn.execute(
                "UPDATE bets SET status = 'resolved', fav_won = ?, realized_pnl = ?, "
                "features_json = ? WHERE id = ?",
                (int(fav_won), realized_pnl, json.dumps(existing), bet_id),
            )
        else:
            self._conn.execute(
                "UPDATE bets SET status = 'resolved', fav_won = ?, realized_pnl = ? WHERE id = ?",
                (int(fav_won), realized_pnl, bet_id),
            )
        self._conn.commit()

    def get_recent_bets(self, limit: int = 100) -> list[dict]:
        cursor = self._conn.execute(
            "SELECT * FROM bets ORDER BY timestamp_ms DESC LIMIT ?",
            (limit,),
        )
        return [dict(row) for row in cursor.fetchall()]

    def get_pnl_summary(self) -> dict:
        cursor = self._conn.execute(
            """
            SELECT
                COUNT(*) as n_bets,
                SUM(stake) as total_wagered,
                SUM(realized_pnl) as total_pnl,
                AVG(CASE WHEN realized_pnl > 0 THEN 1.0 ELSE 0.0 END) as win_rate
            FROM bets
            WHERE status = 'resolved'
            """
        )
        row = cursor.fetchone()
        return dict(row) if row else {}

    # ── Learner state (bandit, Kelly, drift) ───────────────────────────────

    def save_learner_state(self, component: str, state: dict) -> None:
        self._conn.execute(
            """
            INSERT INTO learner_state (component, state_json, updated_at_ms)
            VALUES (?, ?, ?)
            ON CONFLICT(component) DO UPDATE SET
                state_json = excluded.state_json,
                updated_at_ms = excluded.updated_at_ms
            """,
            (component, json.dumps(state), int(datetime.now(timezone.utc).timestamp() * 1000)),
        )
        self._conn.commit()

    def load_learner_state(self, component: str) -> dict | None:
        cursor = self._conn.execute(
            "SELECT state_json FROM learner_state WHERE component = ?",
            (component,),
        )
        row = cursor.fetchone()
        if row:
            return json.loads(row["state_json"])
        return None

    # ── Audit log ──────────────────────────────────────────────────────────

    def log(self, level: str, event: str, payload: dict | None = None) -> None:
        self._conn.execute(
            "INSERT INTO audit_log (timestamp_ms, level, event, payload_json) VALUES (?, ?, ?, ?)",
            (
                int(datetime.now(timezone.utc).timestamp() * 1000),
                level, event, json.dumps(payload or {}),
            ),
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()
