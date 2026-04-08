"""Aguara FastAPI backend + static dashboard.

Run with:
    uvicorn src.api.server:app --host 0.0.0.0 --port 8501

Or:
    python -m src.api.server

Endpoints:
    /                       static dashboard (index.html)
    /api/health             liveness check
    /api/overview           top KPIs
    /api/decisions          recent decisions feed (poll for live updates)
    /api/positions          open + recent bets
    /api/oracle             synthetic CL + binance + on-chain
    /api/learner            bandit + kelly state
    /api/audit              raw audit log entries
"""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse, FileResponse, Response
from fastapi.staticfiles import StaticFiles

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LIVE_DB = PROJECT_ROOT / "data" / "live_state.sqlite"
STATIC_DIR = Path(__file__).parent / "static"

# ── Oracle history time-series buffer ───────────────────────────────────

# Each entry: {ts_ms, synthetic, binance, onchain, polymarket_fav}
_oracle_history: deque = deque(maxlen=600)  # ~20 minutes at 2s cadence


async def _collect_oracle_sample() -> dict | None:
    """Collect one sample of (synthetic, binance, onchain, polymarket_fav) prices."""
    try:
        from src.live.chainlink_synthetic import SyntheticAggregator
        agg = SyntheticAggregator()
        snap = await agg.fetch(force=True)
        if not snap.ok:
            return None

        sample = {
            "ts_ms": int(time.time() * 1000),
            "synthetic": snap.median_price,
            "binance": None,
            "onchain": None,
            "polymarket_fav": None,
        }

        # Binance live
        import httpx
        async with httpx.AsyncClient(timeout=4) as c:
            try:
                r = await c.get("https://api.binance.com/api/v3/ticker/price",
                                params={"symbol": "BTCUSDT"})
                if r.status_code == 200:
                    sample["binance"] = float(r.json()["price"])
            except Exception:
                pass

        # On-chain Chainlink (cached, slow)
        try:
            from src.live.chainlink_client import ChainlinkClient
            cl = ChainlinkClient()
            sample["onchain"] = cl.latest_round().price
        except Exception:
            pass

        # Polymarket favorite price from currently-running 5m market
        try:
            from src.live.polymarket_client import PolymarketClient
            pm = PolymarketClient()
            markets = pm.list_active_markets(coins=["btc"], durations=["5m"],
                                             lookback_slots=0, lookahead_slots=2)
            pm.close()
            now = time.time()
            # Pick the market currently inside its trading window (started, not closed)
            running = [m for m in markets if m.start_ts <= now <= m.end_ts]
            if running:
                m = running[0]
                fav = max(m.up_price or 0.5, m.down_price or 0.5)
                sample["polymarket_fav"] = fav
        except Exception:
            pass

        return sample
    except Exception:
        return None


async def _oracle_history_collector() -> None:
    """Background loop that collects oracle samples every ~2 seconds."""
    while True:
        try:
            sample = await _collect_oracle_sample()
            if sample is not None:
                _oracle_history.append(sample)
        except Exception:
            pass
        await asyncio.sleep(2.0)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(_oracle_history_collector())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


app = FastAPI(title="Aguara", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def no_cache(request: Request, call_next):
    """Disable caching for everything — this is a live dashboard."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


# ── DB helpers ───────────────────────────────────────────────────────────


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(LIVE_DB))
    conn.row_factory = sqlite3.Row
    return conn


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    if "features_json" in d and d["features_json"]:
        try:
            d["features"] = json.loads(d["features_json"])
        except json.JSONDecodeError:
            pass
        del d["features_json"]
    return d


# ── Cached oracle reader (avoid hammering RPC + exchanges) ───────────────


_oracle_cache: dict = {"data": None, "ts": 0.0}
_ORACLE_TTL = 2.0  # seconds


async def _read_oracle() -> dict:
    now = time.time()
    if _oracle_cache["data"] is not None and now - _oracle_cache["ts"] < _ORACLE_TTL:
        return _oracle_cache["data"]

    out: dict[str, Any] = {"ok": False}
    try:
        from src.live.chainlink_synthetic import SyntheticAggregator
        agg = SyntheticAggregator()
        snap = await agg.fetch(force=True)
        out["synthetic_price"] = snap.median_price
        out["synthetic_spread_bps"] = snap.spread_bps
        out["synthetic_n_ok"] = snap.n_ok
        out["synthetic_n_total"] = snap.n_exchanges
        out["synthetic_raw_prices"] = snap.raw_prices
        out["synthetic_raw_ok"] = snap.raw_ok
        out["timestamp_ms"] = snap.timestamp_ms

        # On-chain Chainlink (auxiliary)
        try:
            from src.live.chainlink_client import ChainlinkClient
            cl = ChainlinkClient()
            rd = cl.latest_round()
            out["onchain_chainlink_price"] = rd.price
            out["onchain_chainlink_age_s"] = rd.age_s
            out["onchain_chainlink_round"] = rd.round_id
        except Exception:
            pass

        # Binance comparison
        import httpx
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.get("https://api.binance.com/api/v3/ticker/price",
                            params={"symbol": "BTCUSDT"})
            if r.status_code == 200:
                bn = float(r.json()["price"])
                out["binance_price"] = bn
                if snap.median_price > 0:
                    out["binance_vs_synthetic_bps"] = (bn - snap.median_price) / snap.median_price * 10_000

        out["ok"] = snap.ok
    except Exception as e:
        out["error"] = str(e)

    _oracle_cache["data"] = out
    _oracle_cache["ts"] = now
    return out


# ── Routes ───────────────────────────────────────────────────────────────


@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "ts_ms": int(time.time() * 1000),
        "db_exists": LIVE_DB.exists(),
    }


@app.get("/api/overview")
def overview() -> dict:
    """Top-level KPIs for the header strip."""
    if not LIVE_DB.exists():
        return {"ok": False, "error": "no db"}

    conn = _conn()
    try:
        # All resolved bets
        all_resolved = conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(realized_pnl), 0) AS pnl, "
            "COALESCE(SUM(stake), 0) AS wagered, "
            "SUM(CASE WHEN realized_pnl > 0 THEN 1 ELSE 0 END) AS wins "
            "FROM bets WHERE status = 'resolved'"
        ).fetchone()

        # Pending
        pending = conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(stake), 0) AS at_risk "
            "FROM bets WHERE status IN ('pending', 'filled')"
        ).fetchone()

        # Today (UTC midnight)
        import datetime as dt
        today_ms = int(dt.datetime.now(dt.timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)
        today = conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(realized_pnl), 0) AS pnl, "
            "SUM(CASE WHEN realized_pnl > 0 THEN 1 ELSE 0 END) AS wins "
            "FROM bets WHERE status = 'resolved' AND timestamp_ms >= ?",
            (today_ms,),
        ).fetchone()

        # Decisions today (every market evaluated, including skips)
        decisions_today = conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE event = 'decision' AND timestamp_ms >= ?",
            (today_ms,),
        ).fetchone()[0]

        return {
            "ok": True,
            "total_pnl": float(all_resolved["pnl"] or 0),
            "total_wagered": float(all_resolved["wagered"] or 0),
            "total_bets": int(all_resolved["n"] or 0),
            "total_wins": int(all_resolved["wins"] or 0),
            "win_rate": float((all_resolved["wins"] or 0) / max(1, all_resolved["n"] or 0)),
            "roi": float((all_resolved["pnl"] or 0) / max(1, all_resolved["wagered"] or 1) * 100),
            "pending_n": int(pending["n"] or 0),
            "pending_at_risk": float(pending["at_risk"] or 0),
            "pnl_today": float(today["pnl"] or 0),
            "bets_today": int(today["n"] or 0),
            "wins_today": int(today["wins"] or 0),
            "win_rate_today": float((today["wins"] or 0) / max(1, today["n"] or 0)),
            "decisions_today": int(decisions_today),
        }
    finally:
        conn.close()


@app.get("/api/decisions")
def decisions(
    limit: int = Query(50, ge=1, le=500),
    since_id: int = Query(0, ge=0),
) -> dict:
    """Recent decision events from the audit log.

    Each entry: {id, ts_ms, slug, coin, duration, action, lr_p, xgb_p, ens_p,
    fav_prob, reason, stake?}.

    Pass since_id to fetch only newer rows for incremental updates.
    """
    if not LIVE_DB.exists():
        return {"ok": False, "decisions": []}

    conn = _conn()
    try:
        rows = conn.execute(
            "SELECT id, timestamp_ms, payload_json FROM audit_log "
            "WHERE event = 'decision' AND id > ? "
            "ORDER BY id DESC LIMIT ?",
            (since_id, limit),
        ).fetchall()

        items = []
        for r in rows:
            try:
                payload = json.loads(r["payload_json"])
            except json.JSONDecodeError:
                payload = {}
            items.append({
                "id": int(r["id"]),
                "ts_ms": int(r["timestamp_ms"]),
                **payload,
            })

        max_id = items[0]["id"] if items else since_id
        return {"ok": True, "decisions": items, "max_id": max_id}
    finally:
        conn.close()


@app.get("/api/positions")
def positions(
    limit: int = Query(50, ge=1, le=500),
    variant: str | None = Query(None),
) -> dict:
    """Recent bets — open and resolved. Optional variant filter."""
    if not LIVE_DB.exists():
        return {"ok": False, "positions": []}

    conn = _conn()
    try:
        rows = conn.execute(
            "SELECT * FROM bets ORDER BY timestamp_ms DESC LIMIT ?", (limit * 3 if variant else limit,),
        ).fetchall()
        out = []
        for r in rows:
            d = _row_to_dict(r)
            if variant:
                row_variant = (d.get("features", {}) or {}).get("strategy_variant", "legacy")
                if row_variant != variant:
                    continue
            out.append(d)
            if len(out) >= limit:
                break
        return {"ok": True, "positions": out}
    finally:
        conn.close()


@app.get("/api/oracle")
async def oracle() -> dict:
    """Live oracle: synthetic CL + per-exchange + on-chain + Binance."""
    return await _read_oracle()


@app.get("/api/oracle/history")
def oracle_history(minutes: int = Query(10, ge=1, le=60)) -> dict:
    """Time series of (synthetic, binance, onchain, polymarket_fav) prices.

    Returns up to `minutes` minutes of history at ~2s sample rate.
    """
    cutoff_ms = int(time.time() * 1000) - minutes * 60_000
    samples = [s for s in _oracle_history if s["ts_ms"] >= cutoff_ms]
    return {
        "ok": True,
        "samples": samples,
        "n": len(samples),
    }


@app.get("/api/variant-config")
def variant_config() -> dict:
    """Return the static config (description + knobs) for every defined variant.

    The dashboard uses this to show what each variant is doing differently.
    """
    try:
        from src.live.paper_trader import VARIANT_PRESETS
        out = {}
        for name, cfg in VARIANT_PRESETS.items():
            out[name] = {
                "description": cfg.get("description", ""),
                "kelly": cfg.get("kelly", {}),
                "bandit_threshold": cfg.get("bandit_threshold"),
                "gate_offset": cfg.get("gate_offset"),
                "heuristic_min_bps": cfg.get("heuristic_min_bps"),
                "heuristic_flat_fallback": cfg.get("heuristic_flat_fallback"),
            }
        return {"ok": True, "variants": out}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/variants")
def variants() -> dict:
    """Per-variant breakdown of bets, P&L, and decisions for A/B comparison."""
    if not LIVE_DB.exists():
        return {"ok": False, "variants": []}

    conn = _conn()
    try:
        # Pull all bets and group by variant (variant is in features_json)
        rows = conn.execute(
            "SELECT id, status, stake, predicted_prob, market_price, "
            "fav_won, realized_pnl, features_json, timestamp_ms "
            "FROM bets ORDER BY id DESC LIMIT 5000"
        ).fetchall()

        from collections import defaultdict
        buckets: dict[str, dict] = defaultdict(lambda: {
            "bets_resolved": 0, "bets_pending": 0,
            "wins": 0, "losses": 0,
            "wagered": 0.0, "pnl": 0.0,
            "by_strategy": defaultdict(lambda: {"n": 0, "wins": 0, "pnl": 0.0}),
        })

        for r in rows:
            variant = "unknown"
            strategy = "model"
            try:
                fj = json.loads(r["features_json"]) if r["features_json"] else {}
                variant = fj.get("strategy_variant", "legacy")
                strategy = fj.get("strategy", "model")
            except Exception:
                pass
            b = buckets[variant]
            if r["status"] == "resolved":
                b["bets_resolved"] += 1
                b["wagered"] += float(r["stake"] or 0)
                b["pnl"] += float(r["realized_pnl"] or 0)
                if r["fav_won"]:
                    b["wins"] += 1
                else:
                    b["losses"] += 1
                s = b["by_strategy"][strategy]
                s["n"] += 1
                s["pnl"] += float(r["realized_pnl"] or 0)
                if r["fav_won"]:
                    s["wins"] += 1
            else:
                b["bets_pending"] += 1

        # Also count decisions per variant from the audit log (last 1000)
        decision_rows = conn.execute(
            "SELECT payload_json FROM audit_log WHERE event = 'decision' "
            "ORDER BY id DESC LIMIT 1000"
        ).fetchall()
        decision_counts: dict[str, dict] = defaultdict(lambda: {"total": 0, "by_action": defaultdict(int)})
        for r in decision_rows:
            try:
                p = json.loads(r["payload_json"])
                v = p.get("variant", "legacy")
                a = p.get("action", "unknown")
                decision_counts[v]["total"] += 1
                decision_counts[v]["by_action"][a] += 1
            except Exception:
                continue

        out = []
        all_variants = set(buckets.keys()) | set(decision_counts.keys())
        for v in sorted(all_variants):
            b = buckets.get(v, {})
            d = decision_counts.get(v, {})
            wagered = b.get("wagered", 0.0)
            pnl = b.get("pnl", 0.0)
            resolved = b.get("bets_resolved", 0)
            wins = b.get("wins", 0)
            losses = b.get("losses", 0)
            by_strat = {k: dict(v2) for k, v2 in dict(b.get("by_strategy", {})).items()}
            out.append({
                "variant": v,
                "bets_resolved": resolved,
                "bets_pending": b.get("bets_pending", 0),
                "wins": wins,
                "losses": losses,
                "win_rate": wins / max(1, resolved) if resolved > 0 else 0.0,
                "wagered": wagered,
                "pnl": pnl,
                "roi": (pnl / wagered * 100) if wagered > 0 else 0.0,
                "decisions_total": d.get("total", 0),
                "decisions_by_action": dict(d.get("by_action", {})),
                "by_strategy": by_strat,
            })

        return {"ok": True, "variants": out}
    finally:
        conn.close()


@app.get("/api/learner")
def learner() -> dict:
    """Bandit + Kelly state."""
    if not LIVE_DB.exists():
        return {"ok": False}
    conn = _conn()
    try:
        rows = conn.execute("SELECT * FROM learner_state").fetchall()
        out = {"ok": True}
        for r in rows:
            try:
                out[r["component"]] = json.loads(r["state_json"])
            except json.JSONDecodeError:
                pass
        return out
    finally:
        conn.close()


@app.get("/api/audit")
def audit(limit: int = Query(100, ge=1, le=500)) -> dict:
    """Raw audit log entries."""
    if not LIVE_DB.exists():
        return {"ok": False, "events": []}
    conn = _conn()
    try:
        rows = conn.execute(
            "SELECT id, timestamp_ms, level, event, payload_json "
            "FROM audit_log ORDER BY id DESC LIMIT ?", (limit,),
        ).fetchall()
        events = []
        for r in rows:
            try:
                payload = json.loads(r["payload_json"])
            except json.JSONDecodeError:
                payload = {}
            events.append({
                "id": int(r["id"]),
                "ts_ms": int(r["timestamp_ms"]),
                "level": r["level"],
                "event": r["event"],
                "payload": payload,
            })
        return {"ok": True, "events": events}
    finally:
        conn.close()


# ── Static dashboard ────────────────────────────────────────────────────


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


# Mount static assets last so /api routes take priority
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ── Main ─────────────────────────────────────────────────────────────────


def main() -> None:
    import uvicorn
    uvicorn.run(
        "src.api.server:app",
        host="0.0.0.0",
        port=8501,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
