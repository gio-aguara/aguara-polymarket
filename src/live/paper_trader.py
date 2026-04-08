"""Paper trader — REST-polling implementation.

Real Polymarket markets, real Binance prices, real model predictions.
No actual orders placed; everything goes to SQLite.

Loop:
1. Every 2s, poll Gamma API for active btc-updown-{5m,15m} markets
2. For each new market, start tracking — create a session
3. During entry window (first 60s), poll the orderbook every 2s and store quotes
4. At t=60s, compute features, run model, decide bet, record paper bet
5. After market end_ts + 60s, fetch resolution and update PnL
6. Update online learners (bandit, Kelly)

Run:
    python -m src.live.paper_trader

Watch the dashboard at http://localhost:8501
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import time
from dataclasses import dataclass, field

import joblib
import numpy as np

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, PROJECT_ROOT)

from src.live.binance_client import BinanceClient, Kline
from src.live.chainlink_client import ChainlinkClient
from src.live.chainlink_synthetic import SyntheticAggregator
from src.live.live_features import (
    FEATURE_COLS, HistoryTracker, compute_live_features, features_to_array,
)
from src.live.market_session import MarketSession, MarketSessionManager, SessionState
from src.live.polymarket_client import Market, PolymarketClient, Quote
from src.live.state_store import StateStore
from src.online.bandit_selector import BanditSelector
from src.online.drift_detector import DriftDetector
from src.online.kelly_sizer import KellySizer
from src.online.liquidity_sizer import LiquiditySizer
from src.online.rolling_retrain import RetrainScheduler

logger = logging.getLogger(__name__)

FEE_RATE = 0.072

XGB_MODEL_PATH = os.path.join(PROJECT_ROOT, "data", "models", "xgb_5m.json")
LR_MODEL_PATH = os.path.join(PROJECT_ROOT, "data", "models", "lr_5m.pkl")
THRESHOLDS_PATH = os.path.join(PROJECT_ROOT, "data", "models", "thresholds_5m.json")
STATE_DB = os.path.join(PROJECT_ROOT, "data", "live_state.sqlite")


def calc_pnl(stake: float, fav_prob: float, fav_won: bool) -> float:
    if stake <= 0:
        return 0.0
    fee = (stake / fav_prob) * FEE_RATE * fav_prob * (1 - fav_prob)
    return (stake * (1 / fav_prob - 1) - fee) if fav_won else (-stake - fee)


VARIANT_PRESETS = {
    "conservative": {
        "description": (
            "Tight gates, only bets on strong edges. Quarter-Kelly stakes, "
            "requires ≥15 bps Binance momentum for the heuristic to fire. "
            "No flat-market fallback. Smallest sample but highest expected edge per bet."
        ),
        "kelly": {"base_stake": 100.0, "max_stake": 250.0, "min_stake": 25.0,
                  "kelly_fraction": 0.10, "min_edge": 0.005},
        "bandit_threshold": 0.45,
        "gate_offset": -0.10,
        "heuristic_min_bps": 15,
        "heuristic_flat_fallback": False,
    },
    "moderate": {
        "description": (
            "Balanced — looser gates than conservative, accepts smaller edges, "
            "and falls back to the favorite on flat days. Half-quarter Kelly. "
            "Bets several times per hour. The 'sweet spot' for learning + earning."
        ),
        "kelly": {"base_stake": 100.0, "max_stake": 300.0, "min_stake": 20.0,
                  "kelly_fraction": 0.15, "min_edge": 0.002},
        "bandit_threshold": 0.40,
        "gate_offset": -0.16,
        "heuristic_min_bps": 5,
        "heuristic_flat_fallback": True,
    },
    "super_aggressive": {
        "description": (
            "Maximum activity. Gates almost wide open, bandit threshold 0.35, "
            "no minimum edge required, half-Kelly sizing, and the heuristic "
            "fires on ANY measurable Binance move. Largest stakes — meant to "
            "stress-test the strategy and accumulate data fast. Will likely "
            "have a lower win rate but more learning value."
        ),
        "kelly": {"base_stake": 150.0, "max_stake": 500.0, "min_stake": 30.0,
                  "kelly_fraction": 0.25, "min_edge": 0.000},
        "bandit_threshold": 0.35,
        "gate_offset": -0.22,
        "heuristic_min_bps": 1,
        "heuristic_flat_fallback": True,
    },
}


@dataclass
class PaperTrader:
    coins: list[str] = field(default_factory=lambda: ["btc"])
    durations: list[str] = field(default_factory=lambda: ["5m"])
    poll_interval_s: float = 2.0
    discovery_interval_s: float = 10.0
    variant: str = "moderate"

    def __post_init__(self) -> None:
        self.polymarket = PolymarketClient()
        self.binance = BinanceClient(buffer_size=300)
        self.chainlink: ChainlinkClient | None = None
        try:
            self.chainlink = ChainlinkClient()
            logger.info("Chainlink (on-chain) client connected")
        except Exception as e:
            logger.warning(f"Chainlink client init failed: {e}; features will be missing")
        self.synthetic_cl = SyntheticAggregator(cache_ttl_s=1.0, min_sources=3)
        self.sessions = MarketSessionManager()
        self.history = HistoryTracker(max_history=10)
        self.state = StateStore(STATE_DB)

        self.lr_model = None
        self.xgb_model = None
        self.retrainer: RetrainScheduler | None = None  # set in load_models()

        # Resolve preset config based on the variant
        cfg = VARIANT_PRESETS.get(self.variant, VARIANT_PRESETS["moderate"])
        self._cfg = cfg
        logger.info(f"PaperTrader variant: {self.variant}  config: {cfg}")

        self.kelly = KellySizer(**cfg["kelly"])
        self.bandit = BanditSelector(
            n_tiers=5, min_prob=0.5, max_prob=1.0,
            threshold=cfg["bandit_threshold"],
        )
        self.liquidity = LiquiditySizer(
            max_depth_consumption=0.30, depth_buffer=0.7,
        )
        self.drift = DriftDetector(min_instances=50, delta=0.005, threshold=50)

        self._last_discovery = 0.0
        self._last_kline_refresh = 0.0
        self._bet_id_by_slug: dict[str, int] = {}

    def load_models(self) -> bool:
        import json as _json
        ok = True
        if os.path.exists(LR_MODEL_PATH):
            self.lr_model = joblib.load(LR_MODEL_PATH)
            logger.info(f"Loaded LR from {LR_MODEL_PATH}")
        else:
            logger.warning(f"LR model not found at {LR_MODEL_PATH}")
            ok = False

        if os.path.exists(XGB_MODEL_PATH):
            import xgboost as xgb
            self.xgb_model = xgb.XGBClassifier()
            self.xgb_model.load_model(XGB_MODEL_PATH)
            logger.info(f"Loaded XGBoost from {XGB_MODEL_PATH}")
        else:
            logger.warning(f"XGBoost model not found at {XGB_MODEL_PATH}")
            ok = False

        if os.path.exists(THRESHOLDS_PATH):
            with open(THRESHOLDS_PATH) as f:
                self.thresholds = _json.load(f)
            logger.info(f"Loaded thresholds: {self.thresholds}")
        else:
            self.thresholds = {"xgb_t60": 0.6, "lr_t75_cond": 0.6}
            logger.warning(f"Thresholds not found, using defaults: {self.thresholds}")

        # Variant-specific dual-model gate offset
        offset = self._cfg.get("gate_offset", -0.10)
        loose_xgb = max(0.45, self.thresholds.get("xgb_t60", 0.6) + offset)
        loose_lr = max(0.45, self.thresholds.get("lr_t75_cond", 0.6) + offset)
        self.thresholds = {
            "xgb_t60": loose_xgb,
            "lr_t75_cond": loose_lr,
            "_original": dict(self.thresholds) if "xgb_t60" in self.thresholds else None,
        }
        logger.info(f"Learning-phase thresholds: {self.thresholds}")

        # ── Bootstrap rolling retrainer with historical training data ──
        # The retrainer accumulates live outcomes alongside the historical
        # dataset, weights recent samples higher (exponential decay), and
        # refits XGBoost periodically OR on drift.
        try:
            import polars as pl
            feat_list_path = os.path.join(PROJECT_ROOT, "data", "models", "feature_cols_5m.json")
            if os.path.exists(feat_list_path):
                with open(feat_list_path) as f:
                    trained_cols = _json.load(f)["feature_cols"]
            else:
                trained_cols = []

            xgb_params = {
                "n_estimators": 600, "max_depth": 6, "learning_rate": 0.03,
                "min_child_weight": 30, "subsample": 0.8, "colsample_bytree": 0.8,
                "objective": "binary:logistic", "eval_metric": "logloss",
                "random_state": 42, "n_jobs": -1, "verbosity": 0,
            }
            self.retrainer = RetrainScheduler(
                feature_cols=trained_cols,
                model_params=xgb_params,
                retrain_every=50,        # retrain after every 50 new outcomes
                decay_halflife_days=7.0, # weight last 7 days more heavily
                min_train_samples=1000,
            )

            # Bootstrap with the same data the offline model was trained on
            hist_path = os.path.join(
                PROJECT_ROOT, "backtest_standalone", "backtest_standalone",
                "data", "features_5m_enriched_v4.parquet",
            )
            if os.path.exists(hist_path):
                hist_df = pl.read_parquet(hist_path)
                self.retrainer.initialize(hist_df)
                logger.info(f"Retrainer bootstrapped with {hist_df.height:,} historical rows")
            else:
                logger.warning(f"Historical data not found at {hist_path}; retrainer disabled")
                self.retrainer = None
        except Exception as e:
            logger.warning(f"Retrainer setup failed: {e}; live retraining disabled")
            self.retrainer = None

        return ok

    # Binance bootstrap + live WS stream are now handled by self.binance.start()
    # which is called from the async run loop.

    def discover_markets(self) -> None:
        markets = self.polymarket.list_active_markets(self.coins, self.durations)
        for m in markets:
            if m.slug not in self.sessions.sessions:
                self.sessions.add_market(m)
                self.state.log("info", "market_discovered", {
                    "slug": m.slug, "coin": m.coin, "duration": m.duration,
                    "start_ts": m.start_ts,
                })

    def poll_market_quotes(self, session: MarketSession) -> None:
        """Fetch current orderbook for a market in entry window."""
        market = session.market
        # Buy the favorite — fetch the favorite's book
        fav_token = market.up_token_id if (market.up_price or 0) > 0.5 else market.down_token_id

        book = self.polymarket.get_orderbook(fav_token)
        if not book:
            return

        bids = book.get("bids", [])
        asks = book.get("asks", [])

        # Polymarket returns bids/asks sorted from outside in: best is the LAST element
        best_bid = bids[-1] if bids else None
        best_ask = asks[-1] if asks else None

        try:
            quote = Quote(
                market_slug=market.slug,
                timestamp_ms=int(time.time() * 1000),
                side="Up" if (market.up_price or 0) > 0.5 else "Down",
                bid_price=float(best_bid["price"]) if best_bid else None,
                bid_size=float(best_bid["size"]) if best_bid else None,
                ask_price=float(best_ask["price"]) if best_ask else None,
                ask_size=float(best_ask["size"]) if best_ask else None,
            )
            session.add_quote(quote)
        except (KeyError, ValueError, TypeError):
            return

    def _place_bet_from_heuristic(
        self,
        session: MarketSession,
        heur: dict,
        lr_p: float,
        xgb_p: float,
        ens_p: float,
        market_price: float,
    ) -> None:
        """Place a paper bet based on the heuristic strategy."""
        side = heur["side"]
        stake = float(heur["stake"])
        confidence = float(heur["predicted_prob"])
        fav_is_up = side == "Up"
        token_id = session.market.up_token_id if fav_is_up else session.market.down_token_id

        # Snapshot of BTC spot prices at bet time
        entry_binance = self.binance.prices.latest_tick_price(session.market.coin)
        entry_synthetic = None
        if self.synthetic_cl.last is not None and self.synthetic_cl.last.ok:
            entry_synthetic = self.synthetic_cl.last.median_price
        entry_chainlink = None
        entry_chainlink_age = None
        if self.chainlink is not None:
            try:
                rd = self.chainlink.latest_round()
                entry_chainlink = rd.price
                entry_chainlink_age = rd.age_s
            except Exception:
                pass

        # Actual fill price (ask of favorite side)
        fill_price = None
        latest_quote = session.quotes[-1] if session.quotes else None
        if latest_quote and latest_quote.ask_price is not None:
            fill_price = float(latest_quote.ask_price)
        decision_ts = int(time.time())
        decision_t_secs = decision_ts - session.market.start_ts

        bet_id = self.state.record_bet(
            market_slug=session.market.slug,
            coin=session.market.coin,
            duration=session.market.duration,
            predicted_prob=confidence,
            market_price=market_price,
            stake=stake,
            side=side,
            features={
                "strategy_variant": self.variant,
                "strategy": "heuristic",
                "lr_p": lr_p, "xgb_p": xgb_p, "ens_p": ens_p,
                "reason": heur["reason"],
                "entry_binance_price": entry_binance,
                "entry_synthetic_cl_price": entry_synthetic,
                "entry_onchain_chainlink_price": entry_chainlink,
                "entry_onchain_chainlink_age_s": entry_chainlink_age,
                "entry_market_start_ts": session.market.start_ts,
                "entry_market_end_ts": session.market.end_ts,
                "fill_price": fill_price,
                "decision_ts": decision_ts,
                "decision_t_secs": decision_t_secs,
                "shares_bought": (
                    round(stake / fill_price, 4) if fill_price and fill_price > 0 else None
                ),
                "quote_count_60s": len(session.quotes),
            },
        )
        self.state.update_bet_status(bet_id, "filled", order_id=f"paper_{bet_id}")
        self._bet_id_by_slug[session.market.slug] = bet_id

        session.bet_token_id = token_id
        session.bet_stake = stake
        session.bet_order_id = f"paper_{bet_id}"
        session.predicted_prob = confidence
        session.state = SessionState.BETTED

        self.state.log("info", "decision", {
            "slug": session.market.slug, "coin": session.market.coin,
            "duration": session.market.duration,
            "variant": self.variant,
            "lr_p": round(lr_p, 4), "xgb_p": round(xgb_p, 4),
            "ens_p": round(ens_p, 4),
            "fav_prob": round(market_price, 4),
            "action": "bet_heuristic",
            "side": side,
            "stake": round(stake, 2),
            "reason": heur["reason"],
            "strategy": "heuristic",
        })

        logger.info(
            f"HEURISTIC BET: {session.market.slug} {side} ${stake:.0f} "
            f"@ {market_price:.3f} | {heur['reason']}"
        )

    def _refresh_market_price(self, session: MarketSession) -> None:
        """Update session.market.up_price/down_price from the latest polled quote.

        The discovery-time snapshot is stale by t=60s. Use the most recent
        quote we collected during the entry window.
        """
        if not session.quotes:
            return
        latest = session.quotes[-1]
        if latest.bid_price is None or latest.ask_price is None:
            return
        # The polled side is whichever was the favorite at discovery
        fav_was_up = (session.market.up_price or 0) > 0.5
        mid = (latest.bid_price + latest.ask_price) / 2
        if fav_was_up:
            session.market.up_price = mid
            session.market.down_price = 1.0 - mid
        else:
            session.market.down_price = mid
            session.market.up_price = 1.0 - mid

    def _heuristic_decision(self, session: MarketSession, feats: dict) -> dict | None:
        """Pure-momentum heuristic that doesn't rely on the trained model.

        Logic: bet on the favorite if Binance moved >= 15 bps in the favorite's
        direction during the entry window AND the magnitude is meaningful.

        Returns a decision dict {action, side, stake, predicted_prob, reason}
        or None if no bet.
        """
        spot_60 = float(feats.get("spot_return_60s", 0) or 0)
        spot_300 = float(feats.get("spot_return_300s", 0) or 0)
        market_price = max(session.market.up_price or 0.5, session.market.down_price or 0.5)
        fav_is_up = (session.market.up_price or 0) > 0.5

        # Direction match: spot moved in favorite's direction?
        spot_up = spot_60 > 0
        agreement = (fav_is_up and spot_up) or (not fav_is_up and not spot_up)

        # Magnitude in basis points
        bps_60 = abs(spot_60) * 10_000
        bps_300 = abs(spot_300) * 10_000

        # Variant-specific thresholds
        min_bps = self._cfg.get("heuristic_min_bps", 15)
        flat_fallback = self._cfg.get("heuristic_flat_fallback", False)
        # Tolerate disagreement only when momentum is essentially noise
        disagree_tolerance = 3 if flat_fallback else min_bps

        if not agreement and bps_60 >= disagree_tolerance:
            return {
                "action": "skip_heuristic",
                "reason": f"binance disagrees: spot_60={spot_60*10000:+.0f}bps, fav_is_up={fav_is_up}",
            }
        if bps_60 < min_bps:
            if flat_fallback and market_price >= 0.55:
                confidence = max(0.55, market_price)
                return {
                    "action": "bet_heuristic",
                    "side": "Up" if fav_is_up else "Down",
                    "stake": 15.0,
                    "predicted_prob": round(confidence, 4),
                    "reason": f"flat day, follow market favorite ({market_price:.3f})",
                }
            return {
                "action": "skip_heuristic",
                "reason": f"momentum too small: |spot_60|={bps_60:.0f}bps < {min_bps}bps",
            }

        # Convert magnitude → confidence (clamped 0.55..0.85)
        confidence = 0.55 + min(0.30, (bps_60 - min_bps) / 150.0)

        # Stake size: small for the learning phase
        stake = 20.0 + min(80.0, bps_60 * 1.5)

        return {
            "action": "bet_heuristic",
            "side": "Up" if fav_is_up else "Down",
            "stake": round(stake, 2),
            "predicted_prob": round(confidence, 4),
            "reason": f"binance agrees +{bps_60:.0f}bps in 60s, conf={confidence:.2f}, fav={market_price:.3f}",
        }

    def make_decision(self, session: MarketSession) -> None:
        """At t=60s, compute features, predict, decide, record."""
        if not self.lr_model or not self.xgb_model:
            session.state = SessionState.SKIPPED
            return

        # Update fav_prob from latest live quote (was previously stale at discovery time)
        self._refresh_market_price(session)

        # Pull trade history for the entry window (this is the most important
        # missing input — without it, ~16 trade-derived features are zero).
        try:
            all_trades = self.polymarket.get_trades(
                session.market.condition_id, limit=500,
            )
            window_start_ms = session.market.start_ts * 1000
            window_end_ms = window_start_ms + 60_000
            entry_trades = [
                t for t in all_trades
                if window_start_ms <= t.timestamp_ms <= window_end_ms
            ]
            session.trades = entry_trades
            logger.debug(f"  fetched {len(entry_trades)} entry-window trades for {session.market.slug}")
        except Exception as e:
            logger.warning(f"Trade fetch failed: {e}")

        cross_returns = {
            c: self.binance.prices.get_return(c, session.market.start_ts, 60) or 0.0
            for c in self.coins
        }

        # Read latest synthetic Chainlink Data Stream price from background refresher
        synthetic_dict = None
        snap = self.synthetic_cl.last
        if snap is not None and snap.ok:
            synthetic_dict = {
                "median_price": snap.median_price,
                "spread_bps": snap.spread_bps,
                "n_ok": snap.n_ok,
            }

        feats = compute_live_features(
            session, self.binance.prices, self.history, cross_returns,
            chainlink_client=self.chainlink,
            synthetic_cl=synthetic_dict,
        )

        # Build feature vector matching the TRAINED model's column order.
        # The full FEATURE_COLS list includes new live-only features (Chainlink,
        # synthetic CL, 1s ticks) that aren't in the trained 63-col model. Load
        # the saved feature_cols list and use that for prediction.
        import json as _json
        feat_list_path = os.path.join(PROJECT_ROOT, "data", "models", "feature_cols_5m.json")
        if os.path.exists(feat_list_path):
            with open(feat_list_path) as f:
                trained_cols = _json.load(f)["feature_cols"]
        else:
            trained_cols = FEATURE_COLS[:63]  # fallback

        # Use the actual market price as fav_prob
        market_price = max(session.market.up_price or 0.5, session.market.down_price or 0.5)
        feats["fav_prob"] = market_price
        session.features = feats

        # Build X using only the columns the trained model expects
        X = np.array(
            [[float(feats.get(c, 0.0)) for c in trained_cols]],
            dtype=np.float64,
        )
        try:
            lr_p = float(self.lr_model.predict_proba(X)[:, 1][0])
        except Exception as e:
            logger.warning(f"LR predict failed: {e}; defaulting to 0.5")
            lr_p = 0.5
        # Use the rolling-retrained XGBoost if available, fall back to the
        # static one loaded from disk.
        xgb_for_predict = self.xgb_model
        if self.retrainer is not None and self.retrainer.model is not None:
            xgb_for_predict = self.retrainer.model
        try:
            xgb_p = float(xgb_for_predict.predict_proba(X)[:, 1][0])
        except Exception as e:
            logger.warning(f"XGB predict failed: {e}; defaulting to 0.5")
            xgb_p = 0.5

        ens_p = (lr_p + xgb_p) / 2
        session.predicted_prob = ens_p

        # Dual-model gate
        gate_pass = (xgb_p >= self.thresholds.get("xgb_t60", 0.6)
                     and lr_p >= self.thresholds.get("lr_t75_cond", 0.6))

        if not gate_pass:
            # Model says skip — try the heuristic fallback
            heur = self._heuristic_decision(session, feats)
            if heur and heur.get("action") == "bet_heuristic":
                self._place_bet_from_heuristic(session, heur, lr_p, xgb_p, ens_p, market_price)
                return
            # Neither model nor heuristic wants to bet — log and exit
            session.state = SessionState.SKIPPED
            reason = heur["reason"] if heur else (
                f"xgb {xgb_p:.3f}<{self.thresholds.get('xgb_t60', 0.6):.3f} "
                f"or lr {lr_p:.3f}<{self.thresholds.get('lr_t75_cond', 0.6):.3f}"
            )
            action = "skip_gate" if not heur else heur["action"]
            self.state.log("info", "decision", {
                "slug": session.market.slug, "coin": session.market.coin,
                "duration": session.market.duration,
                "variant": self.variant,
                "lr_p": round(lr_p, 4), "xgb_p": round(xgb_p, 4),
                "ens_p": round(ens_p, 4),
                "fav_prob": round(market_price, 4),
                "action": action,
                "reason": reason,
                "strategy": "model+heuristic",
            })
            return

        # Decision: bandit + Kelly + liquidity
        def _decision_payload(action: str, reason: str, stake: float | None = None) -> dict:
            p = {
                "slug": session.market.slug, "coin": session.market.coin,
                "duration": session.market.duration,
                "variant": self.variant,
                "lr_p": round(lr_p, 4), "xgb_p": round(xgb_p, 4),
                "ens_p": round(ens_p, 4),
                "fav_prob": round(market_price, 4),
                "action": action, "reason": reason,
            }
            if stake is not None:
                p["stake"] = round(stake, 2)
            return p

        if not self.bandit.should_bet(ens_p):
            session.state = SessionState.SKIPPED
            self.state.log("info", "decision",
                _decision_payload("skip_bandit", f"bandit rejected ens_p={ens_p:.3f}"))
            return

        kelly_stake = self.kelly.compute_kelly_stake(ens_p, market_price)
        if kelly_stake <= 0:
            session.state = SessionState.SKIPPED
            self.state.log("info", "decision",
                _decision_payload("skip_kelly", f"kelly stake = 0 (insufficient edge)"))
            return

        adj = self.liquidity.adjust_stake(
            kelly_stake=kelly_stake,
            market_price=market_price,
            ask_depth_60_log=feats.get("ask_depth_60"),
            mean_ask_depth=feats.get("mean_ask_depth"),
        )
        # Learning-phase: allow any stake >= $5 (was $25 in production mode)
        if adj.capped_stake < 5:
            session.state = SessionState.SKIPPED
            self.state.log("info", "decision",
                _decision_payload("skip_liquidity", f"capped stake ${adj.capped_stake:.0f} < $5"))
            return

        # Place paper bet
        fav_is_up = (session.market.up_price or 0) > 0.5
        side = "Up" if fav_is_up else "Down"
        token_id = session.market.up_token_id if fav_is_up else session.market.down_token_id

        # Snapshot of BTC spot prices at bet time (for post-hoc analysis)
        entry_binance = self.binance.prices.latest_tick_price(session.market.coin)
        entry_synthetic = None
        if self.synthetic_cl.last is not None and self.synthetic_cl.last.ok:
            entry_synthetic = self.synthetic_cl.last.median_price
        entry_chainlink = None
        entry_chainlink_age = None
        if self.chainlink is not None:
            try:
                rd = self.chainlink.latest_round()
                entry_chainlink = rd.price
                entry_chainlink_age = rd.age_s
            except Exception:
                pass

        # Actual fill price from latest quote (not the mid we use as fav_prob)
        # When buying the favorite, we cross the spread and hit the ask.
        fill_price = None
        latest_quote = session.quotes[-1] if session.quotes else None
        if latest_quote and latest_quote.ask_price is not None:
            fill_price = float(latest_quote.ask_price)

        # Decision timing within the 5min window (seconds since market start)
        decision_ts = int(time.time())
        decision_t_secs = decision_ts - session.market.start_ts

        bet_id = self.state.record_bet(
            market_slug=session.market.slug,
            coin=session.market.coin,
            duration=session.market.duration,
            predicted_prob=ens_p,
            market_price=market_price,
            stake=adj.capped_stake,
            side=side,
            features={
                "strategy_variant": self.variant,
                "strategy": "model",
                "lr_p": lr_p, "xgb_p": xgb_p, "ens_p": ens_p,
                "depth_consumed": adj.depth_consumed_pct,
                "entry_binance_price": entry_binance,
                "entry_synthetic_cl_price": entry_synthetic,
                "entry_onchain_chainlink_price": entry_chainlink,
                "entry_onchain_chainlink_age_s": entry_chainlink_age,
                "entry_market_start_ts": session.market.start_ts,
                "entry_market_end_ts": session.market.end_ts,
                "spot_return_60s": feats.get("spot_return_60s"),
                "spot_return_300s": feats.get("spot_return_300s"),
                # Order execution detail
                "fill_price": fill_price,             # actual price/share we'd pay (ask)
                "decision_ts": decision_ts,           # unix ts of decision
                "decision_t_secs": decision_t_secs,   # seconds since market start
                "shares_bought": (
                    round(adj.capped_stake / fill_price, 4) if fill_price and fill_price > 0 else None
                ),
                "quote_count_60s": len(session.quotes),
            },
        )
        self.state.update_bet_status(bet_id, "filled", order_id=f"paper_{bet_id}")
        self._bet_id_by_slug[session.market.slug] = bet_id

        session.bet_token_id = token_id
        session.bet_stake = adj.capped_stake
        session.bet_order_id = f"paper_{bet_id}"
        session.state = SessionState.BETTED

        # Log to the audit/decisions feed so the dashboard sees the bet
        self.state.log("info", "decision", {
            "slug": session.market.slug, "coin": session.market.coin,
            "duration": session.market.duration,
            "variant": self.variant,
            "lr_p": round(lr_p, 4), "xgb_p": round(xgb_p, 4),
            "ens_p": round(ens_p, 4),
            "fav_prob": round(market_price, 4),
            "action": "bet",
            "side": side,
            "stake": round(adj.capped_stake, 2),
            "reason": f"model gate+bandit+kelly passed (ens_p={ens_p:.3f})",
            "strategy": "model",
        })

        logger.info(
            f"PAPER BET: {session.market.slug} {side} ${adj.capped_stake:.0f} "
            f"@ {market_price:.3f} (ens_p={ens_p:.3f})"
        )

    def resolve_market(self, session: MarketSession) -> None:
        """Fetch the closed market from Gamma and compute realized PnL."""
        market = self.polymarket._fetch_market_by_slug(session.market.slug)
        if not market or not market.closed:
            return  # not yet resolved by Gamma

        # outcomePrices: ["1","0"] means Up won; ["0","1"] means Down won
        up_won = (market.up_price or 0) >= 0.99

        # Look up the ENTRY price + side from the bet record (NOT the post-resolution
        # market price, which would be 1.0 or 0.0)
        bet_id = self._bet_id_by_slug.get(session.market.slug)
        entry_price = 0.5
        bet_side_is_up = True
        if bet_id:
            try:
                import sqlite3
                conn = sqlite3.connect(STATE_DB)
                conn.row_factory = sqlite3.Row
                row = conn.execute(
                    "SELECT market_price, side FROM bets WHERE id = ?", (bet_id,),
                ).fetchone()
                conn.close()
                if row:
                    entry_price = float(row["market_price"])
                    bet_side_is_up = row["side"] == "Up"
            except Exception as e:
                logger.warning(f"Failed to load entry price for bet {bet_id}: {e}")

        fav_won = (bet_side_is_up == up_won)
        pnl = calc_pnl(session.bet_stake or 0, entry_price, fav_won)

        session.fav_won = fav_won
        session.realized_pnl = pnl

        # Capture exit-time price snapshot for post-hoc analysis
        exit_features = {
            "exit_binance_price": self.binance.prices.latest_tick_price(session.market.coin),
            "exit_synthetic_cl_price": (
                self.synthetic_cl.last.median_price
                if self.synthetic_cl.last is not None and self.synthetic_cl.last.ok
                else None
            ),
            "exit_resolution_up_won": up_won,
            "exit_resolved_at_ms": int(time.time() * 1000),
        }
        try:
            if self.chainlink is not None:
                rd = self.chainlink.latest_round()
                exit_features["exit_onchain_chainlink_price"] = rd.price
                exit_features["exit_onchain_chainlink_age_s"] = rd.age_s
        except Exception:
            pass

        bet_id = self._bet_id_by_slug.get(session.market.slug)
        if bet_id:
            self.state.resolve_bet(bet_id, fav_won, pnl, exit_features=exit_features)

        # Update online learners
        is_profitable = 1 if pnl > 0 else 0
        self.bandit.update(session.predicted_prob or 0.5, is_profitable)
        self.kelly.update(session.predicted_prob or 0.5, is_profitable, pnl)

        if self.drift.update(0 if is_profitable else 1):
            logger.warning("Drift detected!")
            self.state.log("warning", "drift_detected", {"slug": session.market.slug})

        if session.features:
            self.history.add(
                session.market.coin,
                total_vol=session.features.get("early_vol", 0) * 5,
                early_vol=session.features.get("early_vol", 0),
            )

        # Feed the resolved outcome to the rolling retrainer
        if self.retrainer is not None and session.features is not None:
            try:
                outcome_row = dict(session.features)
                outcome_row["is_profitable"] = float(is_profitable)
                outcome_row["start_ts"] = session.market.start_ts
                outcome_row["coin"] = session.market.coin
                triggered = self.retrainer.add_outcome(outcome_row)
                if triggered:
                    logger.info(
                        f"Rolling retrain triggered. New model has "
                        f"{self.retrainer.get_state()['total_samples']:,} samples"
                    )
            except Exception as e:
                logger.warning(f"Retrainer add_outcome failed: {e}")

        # Persist state
        self.state.save_learner_state(f"{self.variant}_bandit", {"stats": self.bandit.get_stats()})
        self.state.save_learner_state(f"{self.variant}_kelly", self.kelly.get_state())

        session.state = SessionState.RESOLVED
        logger.info(
            f"RESOLVED {session.market.slug}: pnl=${pnl:+.2f} "
            f"({'WON' if fav_won else 'LOST'})"
        )

    def tick(self) -> None:
        """One iteration of the main loop."""
        now = time.time()
        now_ms = int(now * 1000)

        # Discover new markets
        if now - self._last_discovery >= self.discovery_interval_s:
            self.discover_markets()
            self._last_discovery = now

        # Binance klines now refreshed automatically via WebSocket — no REST polling needed

        # Poll quotes for sessions in entry window
        for session in list(self.sessions.sessions.values()):
            if session.state in (SessionState.OPENING, SessionState.ENTRY_WINDOW):
                # Only poll if we're inside the entry window
                ms_since_start = now_ms - session.market.start_ts * 1000
                if 0 <= ms_since_start <= 60_000:
                    self.poll_market_quotes(session)
                    if session.state == SessionState.OPENING:
                        session.state = SessionState.ENTRY_WINDOW

        # Decide on markets that hit t=60
        for session in self.sessions.get_decision_ready(now_ms):
            self.make_decision(session)

        # Resolve closed markets
        for session in self.sessions.get_resolved(now_ms):
            self.resolve_market(session)

        # Cleanup old sessions
        self.sessions.cleanup(now_ms, max_age_secs=1800)

    def recover_orphaned_bets(self) -> None:
        """Find bets stuck in 'filled' status and recreate sessions so they can resolve.

        Filters by `strategy_variant` so each variant only recovers its own bets.
        """
        try:
            import sqlite3
            import re
            import json as _json
            conn = sqlite3.connect(STATE_DB)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, market_slug, coin, duration, predicted_prob, "
                "market_price, stake, side, features_json FROM bets WHERE status = 'filled'"
            ).fetchall()
            conn.close()

            recovered = 0
            for r in rows:
                # Variant filter: only recover bets that match this trader's variant.
                # Bets without an explicit variant tag are treated as legacy and
                # only recovered by the default 'moderate' variant to avoid double-claim.
                row_variant = "moderate"
                try:
                    fj = _json.loads(r["features_json"]) if r["features_json"] else {}
                    row_variant = fj.get("strategy_variant", "moderate")
                except Exception:
                    pass
                if row_variant != self.variant:
                    continue
                slug = r["market_slug"]
                if slug in self.sessions.sessions:
                    continue
                m = re.search(r"(\d{10})", slug)
                if not m:
                    continue
                start_ts = int(m.group(1))
                duration_secs = 300 if r["duration"] == "5m" else 900

                # Re-fetch the market via Gamma to get token ids and condition_id
                market = self.polymarket._fetch_market_by_slug(slug)
                if market is None:
                    continue

                session = MarketSession(market=market)
                session.state = SessionState.BETTED
                session.bet_stake = r["stake"]
                session.bet_order_id = f"paper_{r['id']}"
                session.predicted_prob = r["predicted_prob"]
                self.sessions.sessions[slug] = session
                self._bet_id_by_slug[slug] = r["id"]
                recovered += 1

            if recovered > 0:
                logger.info(f"Recovered {recovered} orphaned bet sessions for resolution")
        except Exception as e:
            logger.warning(f"Orphan recovery failed: {e}")

    def bootstrap_history_from_db(self) -> None:
        """Pre-populate the history tracker from recently-resolved bets in SQLite.

        This way lag features (prev_1_vol, prev_2_vol, avg5_vol) aren't all zero
        after a trader restart.
        """
        try:
            import sqlite3
            conn = sqlite3.connect(STATE_DB)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT coin, features_json FROM bets
                WHERE status = 'resolved' AND features_json IS NOT NULL
                ORDER BY timestamp_ms DESC LIMIT 50
                """
            ).fetchall()
            conn.close()

            import json as _json
            count = 0
            for row in reversed(rows):  # oldest first so deque order is right
                try:
                    feats = _json.loads(row["features_json"])
                    early_vol = float(feats.get("early_vol", 0) or 0)
                    self.history.add(row["coin"], total_vol=early_vol * 5, early_vol=early_vol)
                    count += 1
                except Exception:
                    continue
            if count > 0:
                logger.info(f"Bootstrapped history with {count} previous outcomes")
        except Exception as e:
            logger.warning(f"History bootstrap failed: {e}")

    async def run_async(self) -> None:
        logger.info("Paper trader starting")
        if not self.load_models():
            logger.error("Models missing — cannot run. See README for save/export instructions.")
            return

        self.bootstrap_history_from_db()
        self.recover_orphaned_bets()

        self.state.log("info", "paper_trader_started", {
            "coins": self.coins, "durations": self.durations,
        })

        # Start the Binance WebSocket as a background task
        ws_task = asyncio.create_task(self.binance.start(self.coins))

        # Background refresher for synthetic Chainlink Data Stream price
        synth_task = asyncio.create_task(self._refresh_synthetic_cl_loop())

        try:
            while True:
                try:
                    self.tick()
                except Exception as e:
                    logger.exception(f"Tick failed: {e}")
                await asyncio.sleep(self.poll_interval_s)
        except (KeyboardInterrupt, asyncio.CancelledError):
            logger.info("Shutting down")
        finally:
            self.binance._stop_event.set()
            ws_task.cancel()
            synth_task.cancel()
            try:
                await ws_task
            except (asyncio.CancelledError, Exception):
                pass
            try:
                await synth_task
            except (asyncio.CancelledError, Exception):
                pass
            self.polymarket.close()
            self.state.log("info", "paper_trader_stopped", {})
            self.state.close()

    async def _refresh_synthetic_cl_loop(self, interval_s: float = 1.0) -> None:
        """Background loop that refreshes the multi-source price every ~1s."""
        while True:
            try:
                await self.synthetic_cl.fetch(force=True)
            except Exception as e:
                logger.debug(f"Synthetic CL refresh failed: {e}")
            await asyncio.sleep(interval_s)

    def run(self) -> None:
        """Sync wrapper for the async run loop."""
        import asyncio as _asyncio
        try:
            _asyncio.run(self.run_async())
        except KeyboardInterrupt:
            pass


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--coins", nargs="+", default=["btc"])
    parser.add_argument("--durations", nargs="+", default=["5m"])
    parser.add_argument("--poll", type=float, default=2.0)
    parser.add_argument(
        "--variant", default="moderate",
        choices=list(VARIANT_PRESETS.keys()),
        help="Strategy variant. Run multiple processes with different variants for A/B comparison.",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format=f"%(asctime)s [{args.variant}] %(levelname)s: %(message)s",
    )

    trader = PaperTrader(
        coins=args.coins,
        durations=args.durations,
        poll_interval_s=args.poll,
        variant=args.variant,
    )
    trader.run()


if __name__ == "__main__":
    main()
