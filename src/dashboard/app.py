"""Aguara Dashboard — dark edition (multi-page).

Live and backtest monitoring for the Polymarket BTC prediction system.
Aguará = Guaraní for fox.

Run with:
    streamlit run src/dashboard/app.py

Reads from:
    - data/live_state.sqlite (if exists) for live bets/learner state
    - backtest_standalone/.../results/*.json for backtest snapshots
    - reports/ for phase reports
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from streamlit_autorefresh import st_autorefresh

LOCAL_TZ = ZoneInfo("America/Asuncion")

# ── Config ───────────────────────────────────────────────────────────────

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LIVE_DB = PROJECT_ROOT / "data" / "live_state.sqlite"
BACKTEST_RESULTS = PROJECT_ROOT / "backtest_standalone" / "backtest_standalone" / "results"
REPORTS_DIR = PROJECT_ROOT / "reports"

PAGE_CONFIG = {
    "page_title": "Aguara",
    "page_icon": "🦊",
    "layout": "wide",
    "initial_sidebar_state": "expanded",
}

# ── Color palette ────────────────────────────────────────────────────────

COLORS = {
    # Section accents
    "overview": "#00d4ff",  # cyan
    "markets": "#00ff88",   # green
    "oracle": "#ffaa00",    # amber
    "models": "#aa66ff",    # purple
    "history": "#8899aa",   # gray
    # Status
    "positive": "#00ff88",
    "negative": "#ff4466",
    "warning": "#ffaa00",
    "muted": "#5a6878",
    "text": "#e6e6e6",
    # Background layers
    "bg_deep": "#070b15",
    "bg_main": "#0a0e1a",
    "bg_panel": "#141b2d",
    "bg_panel_alt": "#1a2340",
    "border": "#1f2a45",
}

# Exchange brand colors (used for the multi-source grid)
EXCHANGE_BRAND = {
    "Coinbase": {"color": "#0052ff", "letter": "C"},
    "Kraken":   {"color": "#5848d6", "letter": "K"},
    "Bitstamp": {"color": "#00b76b", "letter": "B"},
    "OKX":      {"color": "#cccccc", "letter": "O"},
    "Bybit":    {"color": "#f7a600", "letter": "Y"},
    "Gemini":   {"color": "#00dcfa", "letter": "G"},
}

# ── Styling ──────────────────────────────────────────────────────────────

CUSTOM_CSS = f"""
<style>
    /* App-wide */
    .stApp {{
        background-color: {COLORS["bg_main"]};
    }}
    .main .block-container {{
        padding-top: 1.2rem;
        padding-bottom: 2rem;
        max-width: 1400px;
    }}

    /* Headings */
    h1, h2, h3, h4 {{
        font-family: 'Courier New', monospace !important;
        letter-spacing: 0.05em;
    }}
    h1 {{ color: {COLORS["text"]} !important; }}
    h2 {{ color: {COLORS["overview"]} !important; }}

    /* Sidebar */
    section[data-testid="stSidebar"] {{
        background-color: {COLORS["bg_deep"]} !important;
        border-right: 1px solid {COLORS["border"]};
    }}
    section[data-testid="stSidebar"] .stRadio > label {{
        font-family: 'Courier New', monospace;
        color: {COLORS["text"]};
    }}

    /* Metrics */
    [data-testid="stMetricValue"] {{
        font-family: 'Courier New', monospace;
        font-size: 1.7rem;
        font-weight: bold;
    }}
    [data-testid="stMetricLabel"] {{
        color: {COLORS["muted"]} !important;
        text-transform: uppercase;
        letter-spacing: 0.12em;
        font-size: 0.7rem;
    }}
    [data-testid="stMetricDelta"] {{
        font-family: 'Courier New', monospace;
        font-size: 0.85rem;
    }}

    /* Cards: panel-like containers */
    div[data-testid="stVerticalBlock"] > div[data-testid="stHorizontalBlock"] {{
        gap: 0.75rem;
    }}

    /* DataFrames */
    .stDataFrame {{
        background-color: {COLORS["bg_panel"]};
    }}

    /* Dividers */
    hr {{
        border-color: {COLORS["border"]} !important;
        margin: 0.5rem 0 !important;
    }}

    /* Custom card classes */
    .panel {{
        background-color: {COLORS["bg_panel"]};
        border-left: 3px solid {COLORS["overview"]};
        padding: 0.9rem 1.1rem;
        border-radius: 4px;
        margin-bottom: 0.5rem;
    }}
    .panel-oracle {{ border-left-color: {COLORS["oracle"]}; }}
    .panel-markets {{ border-left-color: {COLORS["markets"]}; }}
    .panel-models {{ border-left-color: {COLORS["models"]}; }}
    .panel-history {{ border-left-color: {COLORS["history"]}; }}

    /* Section headers with icons */
    .section-header {{
        font-family: 'Courier New', monospace;
        font-size: 1.05rem;
        text-transform: uppercase;
        letter-spacing: 0.15em;
        padding: 0.4rem 0;
        margin-top: 0.3rem;
        margin-bottom: 0.5rem;
        border-bottom: 1px solid {COLORS["border"]};
    }}

    /* Exchange badge grid */
    .exchange-card {{
        background: {COLORS["bg_panel"]};
        border: 1px solid {COLORS["border"]};
        border-radius: 6px;
        padding: 0.7rem 0.8rem;
        text-align: left;
    }}
    .exchange-badge {{
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 28px;
        height: 28px;
        border-radius: 6px;
        font-family: 'Courier New', monospace;
        font-weight: bold;
        font-size: 0.95rem;
        color: white;
        margin-right: 0.5rem;
        vertical-align: middle;
    }}
    .exchange-name {{
        font-family: 'Courier New', monospace;
        font-size: 0.75rem;
        color: {COLORS["muted"]};
        text-transform: uppercase;
        letter-spacing: 0.1em;
    }}
    .exchange-price {{
        font-family: 'Courier New', monospace;
        font-size: 1.15rem;
        color: {COLORS["text"]};
        font-weight: bold;
    }}
    .exchange-dev {{
        font-family: 'Courier New', monospace;
        font-size: 0.75rem;
    }}

    /* Status pill */
    .status-pill {{
        display: inline-block;
        padding: 0.2rem 0.6rem;
        border-radius: 999px;
        font-family: 'Courier New', monospace;
        font-size: 0.7rem;
        text-transform: uppercase;
        letter-spacing: 0.1em;
    }}
    .status-live {{ background: rgba(0,255,136,0.15); color: {COLORS["positive"]}; }}
    .status-demo {{ background: rgba(255,170,0,0.15); color: {COLORS["warning"]}; }}
    .status-off  {{ background: rgba(136,153,170,0.15); color: {COLORS["muted"]}; }}

    /* Hide hamburger + footer */
    #MainMenu, footer {{ visibility: hidden; }}
</style>
"""

# Plotly base template
PLOT_TEMPLATE_BASE = {
    "paper_bgcolor": COLORS["bg_main"],
    "plot_bgcolor": COLORS["bg_panel"],
    "font": {"color": COLORS["text"], "family": "Courier New, monospace"},
    "xaxis": {"gridcolor": COLORS["border"], "zerolinecolor": COLORS["bg_panel_alt"]},
    "yaxis": {"gridcolor": COLORS["border"], "zerolinecolor": COLORS["bg_panel_alt"]},
}

# ── Data loading ─────────────────────────────────────────────────────────


@st.cache_data(ttl=2)
def load_bets() -> pd.DataFrame:
    if not LIVE_DB.exists():
        return pd.DataFrame()
    conn = sqlite3.connect(str(LIVE_DB))
    try:
        df = pd.read_sql("SELECT * FROM bets ORDER BY timestamp_ms DESC", conn)
        if len(df) > 0:
            df["datetime"] = pd.to_datetime(df["timestamp_ms"], unit="ms", utc=True).dt.tz_convert(LOCAL_TZ)
        return df
    finally:
        conn.close()


@st.cache_data(ttl=2)
def load_learner_state() -> dict:
    if not LIVE_DB.exists():
        return {}
    conn = sqlite3.connect(str(LIVE_DB))
    try:
        df = pd.read_sql("SELECT * FROM learner_state", conn)
        state = {}
        for _, row in df.iterrows():
            state[row["component"]] = json.loads(row["state_json"])
        return state
    finally:
        conn.close()


@st.cache_data(ttl=10)
def load_audit_log(limit: int = 100) -> pd.DataFrame:
    if not LIVE_DB.exists():
        return pd.DataFrame()
    conn = sqlite3.connect(str(LIVE_DB))
    try:
        df = pd.read_sql(
            f"SELECT * FROM audit_log ORDER BY timestamp_ms DESC LIMIT {limit}", conn,
        )
        if len(df) > 0:
            df["datetime"] = pd.to_datetime(df["timestamp_ms"], unit="ms", utc=True).dt.tz_convert(LOCAL_TZ)
        return df
    finally:
        conn.close()


@st.cache_data(ttl=30)
def load_backtest_summary(duration: str) -> dict:
    path = BACKTEST_RESULTS / f"backtest_summary_{duration}.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text())


@st.cache_data(ttl=3)
def load_oracle_state() -> dict:
    """Read multi-source synthetic price + on-chain Chainlink + Binance."""
    out = {"ok": False}
    try:
        import asyncio as _asyncio
        import sys as _sys
        _sys.path.insert(0, str(PROJECT_ROOT))
        from src.live.chainlink_client import ChainlinkClient
        from src.live.chainlink_synthetic import SyntheticAggregator
        import httpx as _httpx

        agg = SyntheticAggregator()
        snap = _asyncio.run(agg.fetch())
        out["synthetic_price"] = snap.median_price
        out["synthetic_spread_bps"] = snap.spread_bps
        out["synthetic_n_ok"] = snap.n_ok
        out["synthetic_n_total"] = snap.n_exchanges
        out["synthetic_raw_prices"] = snap.raw_prices
        out["synthetic_raw_ok"] = snap.raw_ok

        try:
            cl = ChainlinkClient()
            rd = cl.latest_round()
            out["onchain_chainlink_price"] = rd.price
            out["onchain_chainlink_age_s"] = rd.age_s
            out["onchain_chainlink_round"] = rd.round_id
        except Exception:
            pass

        r = _httpx.get(
            "https://api.binance.com/api/v3/ticker/price",
            params={"symbol": "BTCUSDT"}, timeout=5,
        )
        if r.status_code == 200:
            binance_price = float(r.json()["price"])
            out["binance_price"] = binance_price
            if snap.median_price > 0:
                out["binance_vs_synthetic_bps"] = (binance_price - snap.median_price) / snap.median_price * 10_000
        out["ok"] = snap.ok
    except Exception as e:
        out["error"] = str(e)
    return out


# ── Format helpers ───────────────────────────────────────────────────────


def fmt_dollar(v: float) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    if abs(v) >= 1_000_000:
        return f"${v/1_000_000:+.2f}M"
    if abs(v) >= 1_000:
        return f"${v/1_000:+.1f}K"
    return f"${v:+,.0f}"


def fmt_pct(v: float) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    return f"{v:+.1f}%"


def color_delta(v: float) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "off"
    return "normal" if v >= 0 else "inverse"


def section_header(title: str, color_key: str = "overview") -> None:
    color = COLORS.get(color_key, COLORS["overview"])
    st.markdown(
        f'<div class="section-header" style="color:{color}; '
        f'border-bottom-color:{color};">{title}</div>',
        unsafe_allow_html=True,
    )


# ── Sidebar ──────────────────────────────────────────────────────────────


def render_sidebar() -> str:
    with st.sidebar:
        # Brand
        st.markdown(
            f'<div style="text-align:center; padding-top:0.5rem;">'
            f'<div style="font-size:2.6rem; line-height:1;">🦊</div>'
            f'<div style="font-family:Courier New, monospace; font-size:1.6rem; '
            f'color:{COLORS["overview"]}; letter-spacing:0.2em; font-weight:bold; margin-top:0.3rem;">'
            f'AGUARA</div>'
            f'<div style="font-family:Courier New, monospace; font-size:0.65rem; '
            f'color:{COLORS["muted"]}; letter-spacing:0.15em; margin-top:0.2rem;">'
            f'POLYMARKET BTC PREDICTION</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        st.markdown('<hr>', unsafe_allow_html=True)

        # Navigation
        page = st.radio(
            "navigation",
            options=[
                "◆ Overview",
                "◉ Markets & Bets",
                "⚡ Oracle",
                "🧠 Models",
                "📜 History",
            ],
            label_visibility="collapsed",
        )

        st.markdown('<hr>', unsafe_allow_html=True)

        # Live status
        local_now = datetime.now(LOCAL_TZ)
        if LIVE_DB.exists():
            status_html = f'<span class="status-pill status-demo">● LIVE</span>'
        else:
            status_html = f'<span class="status-pill status-off">○ OFFLINE</span>'

        st.markdown(
            f'<div style="text-align:center; padding:0.3rem 0;">'
            f'{status_html}'
            f'<div style="font-family:Courier New, monospace; font-size:0.8rem; '
            f'color:{COLORS["muted"]}; margin-top:0.4rem;">'
            f'{local_now.strftime("%H:%M:%S")} {local_now.strftime("%Z")}</div>'
            f'<div style="font-family:Courier New, monospace; font-size:0.7rem; '
            f'color:{COLORS["muted"]}; margin-top:0.1rem;">'
            f'{local_now.strftime("%Y-%m-%d")}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        st.markdown('<hr>', unsafe_allow_html=True)

        # Quick stats
        bets_df = load_bets()
        resolved = bets_df[bets_df["status"] == "resolved"] if len(bets_df) > 0 else pd.DataFrame()
        if len(resolved) > 0:
            total_pnl = float(resolved["realized_pnl"].sum())
            wins = int((resolved["realized_pnl"] > 0).sum())
            wr = wins / len(resolved) * 100
            st.markdown(
                f'<div style="text-align:center; padding:0.3rem 0;">'
                f'<div style="font-family:Courier New, monospace; font-size:0.65rem; '
                f'color:{COLORS["muted"]}; letter-spacing:0.12em;">TOTAL P&L</div>'
                f'<div style="font-family:Courier New, monospace; font-size:1.4rem; '
                f'color:{COLORS["positive"] if total_pnl >= 0 else COLORS["negative"]};">'
                f'{fmt_dollar(total_pnl)}</div>'
                f'<div style="font-family:Courier New, monospace; font-size:0.7rem; '
                f'color:{COLORS["muted"]}; margin-top:0.4rem;">'
                f'{len(resolved):,} bets · {wr:.0f}% WR</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

        st.markdown('<hr>', unsafe_allow_html=True)
        st.markdown(
            f'<div style="text-align:center; font-family:Courier New, monospace; '
            f'font-size:0.6rem; color:{COLORS["muted"]}; padding-top:1rem;">'
            f'aguará · dark edition'
            f'</div>',
            unsafe_allow_html=True,
        )

    return page.split(" ", 1)[1]  # strip the icon


# ── Page: Overview ───────────────────────────────────────────────────────


def render_kpi_row(bets: pd.DataFrame) -> None:
    resolved = bets[bets["status"] == "resolved"] if len(bets) > 0 else pd.DataFrame()
    pending = bets[bets["status"].isin(["pending", "filled"])] if len(bets) > 0 else pd.DataFrame()

    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        total_pnl = float(resolved["realized_pnl"].sum()) if len(resolved) > 0 else 0.0
        st.metric("Total P&L", fmt_dollar(total_pnl),
                  delta=fmt_dollar(total_pnl) if total_pnl != 0 else None,
                  delta_color=color_delta(total_pnl))
    with col2:
        wagered = float(resolved["stake"].sum()) if len(resolved) > 0 else 0.0
        roi = (total_pnl / wagered * 100) if wagered > 0 else 0.0
        st.metric("ROI", fmt_pct(roi), delta=f"on {fmt_dollar(wagered)}" if wagered > 0 else None)
    with col3:
        st.metric("Resolved", f"{len(resolved):,}",
                  delta=f"{len(pending)} pending" if len(pending) > 0 else None)
    with col4:
        if len(resolved) > 0:
            wins = int((resolved["realized_pnl"] > 0).sum())
            wr = wins / len(resolved) * 100
            st.metric("Win rate", f"{wr:.1f}%", delta=f"{wins}W / {len(resolved)-wins}L")
        else:
            st.metric("Win rate", "—")
    with col5:
        car = float(pending["stake"].sum()) if len(pending) > 0 else 0.0
        st.metric("At risk", fmt_dollar(car))


def render_pnl_curve(bets: pd.DataFrame) -> None:
    section_header("CUMULATIVE P&L", "overview")

    resolved = bets[bets["status"] == "resolved"].copy() if len(bets) > 0 else pd.DataFrame()
    if len(resolved) == 0:
        st.info("No resolved bets yet. Live trader is running and will populate this as bets resolve.")
        return

    resolved = resolved.sort_values("timestamp_ms")
    resolved["cumulative_pnl"] = resolved["realized_pnl"].cumsum()
    resolved["running_max"] = resolved["cumulative_pnl"].cummax()
    resolved["drawdown"] = resolved["cumulative_pnl"] - resolved["running_max"]

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=resolved["datetime"], y=resolved["cumulative_pnl"],
        mode="lines", name="Cumulative P&L",
        line=dict(color=COLORS["overview"], width=2),
        fill="tozeroy", fillcolor="rgba(0,212,255,0.08)",
    ))
    fig.add_trace(go.Scatter(
        x=resolved["datetime"], y=resolved["running_max"],
        mode="lines", name="Peak", line=dict(color=COLORS["positive"], width=1, dash="dot"),
    ))
    fig.update_layout(
        **PLOT_TEMPLATE_BASE, height=320,
        margin=dict(l=0, r=0, t=10, b=0),
        showlegend=True,
        legend=dict(x=0.01, y=0.99, bgcolor="rgba(0,0,0,0)"),
        hovermode="x unified",
    )
    st.plotly_chart(fig, use_container_width=True)

    col1, col2, col3 = st.columns(3)
    col1.metric("Max drawdown", fmt_dollar(float(resolved["drawdown"].min())))
    col2.metric("Best bet", fmt_dollar(float(resolved["realized_pnl"].max())))
    col3.metric("Worst bet", fmt_dollar(float(resolved["realized_pnl"].min())))


def page_overview(bets: pd.DataFrame, state: dict) -> None:
    st.markdown("## OVERVIEW")
    render_kpi_row(bets)
    st.markdown("<br>", unsafe_allow_html=True)
    render_pnl_curve(bets)

    st.markdown("<br>", unsafe_allow_html=True)
    section_header("SYSTEM HEALTH", "overview")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Live DB", "✓ Connected" if LIVE_DB.exists() else "✗ Not found")
    col2.metric("Backtest results", "✓" if BACKTEST_RESULTS.exists() else "✗")
    col3.metric("Binance cache", "✓" if (PROJECT_ROOT / "backtest_standalone/backtest_standalone/data/binance").exists() else "✗")
    chainlink_dir = PROJECT_ROOT / "backtest_standalone/backtest_standalone/data/chainlink"
    col4.metric("Chainlink backfill", "✓" if chainlink_dir.exists() else "✗")


# ── Page: Markets & Bets ─────────────────────────────────────────────────


def page_markets(bets: pd.DataFrame, state: dict) -> None:
    st.markdown("## MARKETS & BETS")

    # Recent bets table
    section_header("RECENT BETS", "markets")
    if len(bets) == 0:
        st.info("No bets recorded yet.")
    else:
        display = bets.head(40)[
            ["datetime", "market_slug", "coin", "duration", "predicted_prob",
             "market_price", "stake", "side", "status", "realized_pnl"]
        ].copy()
        display["datetime"] = display["datetime"].dt.strftime("%m-%d %H:%M:%S")
        display["predicted_prob"] = display["predicted_prob"].apply(lambda v: f"{v:.3f}")
        display["market_price"] = display["market_price"].apply(lambda v: f"{v:.3f}")
        display["stake"] = display["stake"].apply(lambda v: f"${v:.0f}")
        display["realized_pnl"] = display["realized_pnl"].apply(
            lambda v: fmt_dollar(v) if pd.notna(v) else "—"
        )
        display.columns = ["Time", "Slug", "Coin", "Dur", "Pred", "Price", "Stake", "Side", "Status", "P&L"]
        st.dataframe(display, use_container_width=True, hide_index=True, height=460)

    st.markdown("<br>", unsafe_allow_html=True)

    col_left, col_right = st.columns([3, 2])

    with col_left:
        section_header("BANDIT TIER STATS", "markets")
        bandit_state = state.get("bandit", {})
        stats = bandit_state.get("stats", [])
        if not stats:
            st.info("No bandit state yet.")
        else:
            df = pd.DataFrame(stats)
            if len(df) == 0:
                st.info("No bandit trials yet.")
            else:
                fig = go.Figure()
                colors_per_bar = [COLORS["markets"] if r["win_rate"] >= 0.5 else COLORS["warning"]
                                  for r in stats]
                fig.add_trace(go.Bar(
                    x=df["range"].astype(str), y=df["trials"],
                    marker=dict(color=colors_per_bar),
                    text=[f"WR {r['win_rate']*100:.0f}%" if r['trials'] > 0 else ""
                          for r in stats],
                    textposition="outside",
                    textfont=dict(color=COLORS["text"], family="Courier New"),
                    name="Trials",
                ))
                fig.update_layout(
                    **PLOT_TEMPLATE_BASE, height=300,
                    margin=dict(l=0, r=0, t=20, b=0),
                    showlegend=False,
                )
                st.plotly_chart(fig, use_container_width=True)

    with col_right:
        section_header("KELLY STATE", "markets")
        kelly = state.get("kelly", {})
        if not kelly:
            st.info("No Kelly state yet.")
        else:
            st.metric("Calibration ratio", f"{kelly.get('calibration_ratio', 0):.3f}",
                      delta="1.0 = perfect", delta_color="off")
            st.metric("Rolling accuracy", f"{kelly.get('rolling_accuracy', 0):.3f}")
            st.metric("Rolling Brier", f"{kelly.get('rolling_brier', 0):.4f}")
            st.metric("Samples in window", f"{kelly.get('calibration_samples', 0):,}")


# ── Page: Oracle ─────────────────────────────────────────────────────────


def render_exchange_card(exchange: str, price: float, ok: bool, dev_bps: float | None) -> str:
    brand = EXCHANGE_BRAND.get(exchange, {"color": "#888", "letter": "?"})
    badge = (
        f'<div class="exchange-badge" style="background:{brand["color"]};">'
        f'{brand["letter"]}</div>'
    )
    if not ok:
        return (
            f'<div class="exchange-card" style="opacity:0.4;">'
            f'{badge}'
            f'<span class="exchange-name">{exchange}</span><br>'
            f'<span class="exchange-price">offline</span>'
            f'</div>'
        )
    dev_color = COLORS["muted"]
    dev_str = "—"
    if dev_bps is not None:
        dev_color = COLORS["positive"] if dev_bps >= 0 else COLORS["negative"]
        dev_str = f"{dev_bps:+.1f} bps"
    return (
        f'<div class="exchange-card">'
        f'{badge}'
        f'<span class="exchange-name">{exchange}</span><br>'
        f'<span class="exchange-price">${price:,.2f}</span>&nbsp;&nbsp;'
        f'<span class="exchange-dev" style="color:{dev_color};">{dev_str}</span>'
        f'</div>'
    )


def page_oracle(bets: pd.DataFrame, state: dict) -> None:
    st.markdown("## ORACLE")

    oracle = load_oracle_state()
    if not oracle.get("ok"):
        st.warning(f"Oracle read error: {oracle.get('error', 'unknown')}")
        return

    syn_price = oracle.get("synthetic_price", 0)
    syn_spread = oracle.get("synthetic_spread_bps", 0)
    syn_n = oracle.get("synthetic_n_ok", 0)
    syn_total = oracle.get("synthetic_n_total", 6)
    bn_price = oracle.get("binance_price", 0)
    bn_vs_syn = oracle.get("binance_vs_synthetic_bps", 0)
    onchain_price = oracle.get("onchain_chainlink_price", 0)
    onchain_age = oracle.get("onchain_chainlink_age_s", 0)

    # Top row: synthetic + binance + onchain
    section_header("SYNTHETIC CHAINLINK DATA STREAM", "oracle")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Synthetic CL", f"${syn_price:,.2f}",
                delta=f"{syn_n}/{syn_total} sources", delta_color="off")
    col2.metric("Binance BTC/USDT", f"${bn_price:,.2f}",
                delta=f"{bn_vs_syn:+.1f} bps vs synth",
                delta_color=color_delta(bn_vs_syn))
    col3.metric("Source dispersion", f"{syn_spread:.1f} bps",
                delta="tight" if syn_spread < 5 else ("normal" if syn_spread < 15 else "wide"),
                delta_color="off")
    col4.metric("On-chain CL (aux)", f"${onchain_price:,.2f}" if onchain_price else "—",
                delta=f"{int(onchain_age)}s old" if onchain_age else None,
                delta_color="off")

    st.markdown("<br>", unsafe_allow_html=True)

    # Per-exchange grid
    section_header("EXCHANGES", "oracle")
    raw_prices = oracle.get("synthetic_raw_prices", {})
    raw_ok = oracle.get("synthetic_raw_ok", {})
    if raw_prices:
        cols = st.columns(3)
        ordered = ["Coinbase", "Kraken", "Bitstamp", "OKX", "Bybit", "Gemini"]
        for i, ex in enumerate(ordered):
            if ex not in raw_prices:
                continue
            price = raw_prices[ex]
            ok = raw_ok.get(ex, False)
            dev = (price - syn_price) / syn_price * 10_000 if syn_price > 0 and ok else None
            with cols[i % 3]:
                st.markdown(render_exchange_card(ex, price, ok, dev), unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # Deviation visualization (Binance vs synthetic over time would be ideal,
    # but we don't have a historical buffer yet — show a gauge for now)
    section_header("BINANCE / SYNTHETIC SPREAD", "oracle")
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=bn_vs_syn,
        title={"text": "Binance − Synthetic CL (bps)",
               "font": {"color": COLORS["muted"], "size": 13}},
        number={"font": {"color": COLORS["oracle"], "size": 38},
                "suffix": " bps"},
        gauge={
            "axis": {"range": [-30, 30], "tickcolor": COLORS["muted"],
                     "tickfont": {"color": COLORS["muted"], "size": 11}},
            "bar": {"color": COLORS["oracle"], "thickness": 0.3},
            "bgcolor": COLORS["bg_panel"],
            "borderwidth": 1, "bordercolor": COLORS["border"],
            "steps": [
                {"range": [-30, -10], "color": "rgba(255,68,102,0.15)"},
                {"range": [-10, 10],  "color": "rgba(0,255,136,0.10)"},
                {"range": [10, 30],   "color": "rgba(255,170,0,0.15)"},
            ],
            "threshold": {
                "line": {"color": COLORS["text"], "width": 2},
                "thickness": 0.75,
                "value": 0,
            },
        },
    ))
    fig.update_layout(
        paper_bgcolor=COLORS["bg_main"],
        font={"color": COLORS["text"], "family": "Courier New"},
        height=240,
        margin=dict(l=20, r=20, t=20, b=10),
    )
    st.plotly_chart(fig, use_container_width=True)


# ── Page: Models ─────────────────────────────────────────────────────────


def page_models(bets: pd.DataFrame, state: dict) -> None:
    st.markdown("## MODELS")

    section_header("OFFLINE BACKTEST RESULTS", "models")

    col1, col2 = st.columns(2)
    for col, duration in [(col1, "5m"), (col2, "15m")]:
        with col:
            summary = load_backtest_summary(duration)
            if not summary:
                st.info(f"No backtest summary for {duration}")
                continue

            st.markdown(
                f'<div class="panel panel-models">'
                f'<div style="font-family:Courier New, monospace; font-size:0.85rem; '
                f'color:{COLORS["models"]}; text-transform:uppercase; letter-spacing:0.15em;">'
                f'{duration} markets</div></div>',
                unsafe_allow_html=True,
            )

            dual = summary.get("dual_model", {})
            gbt = summary.get("gbt", {})
            lr = summary.get("logistic", {})

            sc1, sc2, sc3 = st.columns(3)
            sc1.metric("Dual ROI", fmt_pct(dual.get("roi", 0)))
            sc2.metric("Dual P&L", fmt_dollar(dual.get("pnl", 0)))
            sc3.metric("Bets", f"{dual.get('bets', 0):,}")

            lc1, lc2 = st.columns(2)
            lc1.metric("LogReg AUC", f"{lr.get('auc', 0):.4f}")
            lc2.metric("GBT AUC", f"{gbt.get('auc', 0):.4f}")

    st.markdown("<br>", unsafe_allow_html=True)

    section_header("MODEL FILES ON DISK", "models")
    models_dir = PROJECT_ROOT / "data" / "models"
    if models_dir.exists():
        files = sorted(models_dir.iterdir())
        rows = []
        for f in files:
            if f.is_file():
                rows.append({
                    "File": f.name,
                    "Size (KB)": f"{f.stat().st_size / 1024:.1f}",
                    "Modified": datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
                })
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.info("No model files yet.")
    else:
        st.info("Models directory not yet created.")


# ── Page: History ────────────────────────────────────────────────────────


def page_history(bets: pd.DataFrame, state: dict) -> None:
    st.markdown("## HISTORY")

    section_header("AUDIT LOG", "history")
    log = load_audit_log(limit=200)
    if len(log) == 0:
        st.info("No events logged.")
    else:
        display = log[["datetime", "level", "event", "payload_json"]].copy()
        display["datetime"] = display["datetime"].dt.strftime("%m-%d %H:%M:%S")
        display.columns = ["Time", "Level", "Event", "Payload"]
        st.dataframe(display, use_container_width=True, hide_index=True, height=520)


# ── Main ─────────────────────────────────────────────────────────────────


def main() -> None:
    st.set_page_config(**PAGE_CONFIG)
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    st_autorefresh(interval=2000, key="dashboard_refresh")

    page = render_sidebar()

    bets = load_bets()
    state = load_learner_state()

    if page == "Overview":
        page_overview(bets, state)
    elif page == "Markets & Bets":
        page_markets(bets, state)
    elif page == "Oracle":
        page_oracle(bets, state)
    elif page == "Models":
        page_models(bets, state)
    elif page == "History":
        page_history(bets, state)


if __name__ == "__main__":
    main()
