"""Live trading orchestrator.

The main loop that:
1. Maintains live data streams (Binance + Polymarket)
2. Detects new markets opening, buffers their first 60s
3. Computes features at t=60, runs prediction
4. Decides bet via dual-model gate → bandit → Kelly → liquidity cap
5. Places order via Polymarket CLOB
6. Tracks resolution, computes realized PnL
7. Updates online learners (bandit, Kelly, drift)
8. Persists state to SQLite

This is a SCAFFOLD. Wire-up to actual order placement requires:
- py-clob-client installation + funded wallet credentials
- Real WebSocket connections (commented stubs in binance_client / polymarket_client)
- Tested error handling and reconnection logic

To run a paper-trading version:
    python -m src.live.live_pipeline --paper
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import time

import joblib
import numpy as np
import xgboost as xgb

from src.live.binance_client import BinanceClient
from src.live.live_features import (
    FEATURE_COLS, HistoryTracker, compute_live_features, features_to_array,
)
from src.live.market_session import (
    MarketSession, MarketSessionManager, SessionState,
)
from src.live.polymarket_client import PolymarketClient
from src.live.state_store import StateStore
from src.online.bandit_selector import BanditSelector
from src.online.drift_detector import DriftDetector
from src.online.kelly_sizer import KellySizer
from src.online.liquidity_sizer import LiquiditySizer

logger = logging.getLogger(__name__)


# Tuned model parameters from Phase 5
XGB_PARAMS = {
    "n_estimators": 600, "max_depth": 6, "learning_rate": 0.03,
    "min_child_weight": 30, "subsample": 0.8, "colsample_bytree": 0.8,
    "objective": "binary:logistic", "eval_metric": "logloss",
    "random_state": 42, "n_jobs": -1, "verbosity": 0,
}


class LivePipeline:
    """Main orchestrator for live trading."""

    def __init__(
        self,
        coins: list[str],
        durations: list[str],
        models_dir: str,
        state_db: str,
        paper_trading: bool = True,
    ) -> None:
        self.coins = coins
        self.durations = durations
        self.paper_trading = paper_trading

        # Data clients
        self.binance = BinanceClient(buffer_size=300)
        self.polymarket = PolymarketClient()

        # Session and state management
        self.sessions = MarketSessionManager()
        self.state = StateStore(state_db)
        self.history = HistoryTracker(max_history=10)

        # Models (loaded from disk)
        self.models_dir = models_dir
        self.lr_model = None
        self.xgb_model = None
        self.thresholds: dict = {}

        # Online learners
        self.kelly = KellySizer(
            base_stake=100.0, max_stake=500.0, min_stake=25.0, kelly_fraction=0.5,
        )
        self.bandit = BanditSelector(
            n_tiers=5, min_prob=0.5, max_prob=1.0, threshold=0.52,
        )
        self.drift = DriftDetector(min_instances=50, delta=0.005, threshold=50)
        self.liquidity = LiquiditySizer(
            max_depth_consumption=0.30, depth_buffer=0.7,
        )

        # Wire client callbacks
        self.polymarket.on_quote(self.sessions.on_quote)
        self.polymarket.on_trade(self.sessions.on_trade)

    # ── Setup / teardown ───────────────────────────────────────────────────

    def load_models(self) -> None:
        """Load trained LR + XGBoost from disk."""
        lr_path = os.path.join(self.models_dir, "logistic_15m.pkl")
        xgb_path = os.path.join(self.models_dir, "xgb_final.json")

        if os.path.exists(lr_path):
            self.lr_model = joblib.load(lr_path)
            logger.info(f"Loaded LogReg from {lr_path}")
        else:
            logger.warning(f"LogReg model not found at {lr_path}")

        if os.path.exists(xgb_path):
            self.xgb_model = xgb.XGBClassifier(**XGB_PARAMS)
            self.xgb_model.load_model(xgb_path)
            logger.info(f"Loaded XGBoost from {xgb_path}")
        else:
            logger.warning(f"XGBoost model not found at {xgb_path}")

        # Thresholds were saved alongside models; for now hardcode placeholders
        self.thresholds = {"xgb_t60": 0.6, "lr_t75_cond": 0.6}

    def restore_learner_state(self) -> None:
        """Restore bandit/Kelly/drift state from SQLite if present."""
        for component, obj in [
            ("bandit", self.bandit),
            ("kelly", self.kelly),
            ("drift", self.drift),
        ]:
            state = self.state.load_learner_state(component)
            if state:
                logger.info(f"Restored {component} state: {state}")
                # TODO: implement set_state on each learner

    def persist_learner_state(self) -> None:
        self.state.save_learner_state("bandit", {"stats": self.bandit.get_stats()})
        self.state.save_learner_state("kelly", self.kelly.get_state())
        # drift state not exposed yet

    # ── Main loop ──────────────────────────────────────────────────────────

    async def run(self) -> None:
        logger.info(f"Starting LivePipeline (paper={self.paper_trading}, "
                    f"coins={self.coins}, durations={self.durations})")
        self.load_models()
        self.restore_learner_state()
        self.state.log("info", "pipeline_started", {"paper": self.paper_trading})

        # Start data streams
        await self.binance.start(coins=self.coins)
        # TODO: start polymarket WS subscription once we have asset_ids

        # Main loop
        try:
            while True:
                await self._tick()
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            logger.info("Shutting down")
        finally:
            await self.binance.stop()
            self.persist_learner_state()
            self.state.close()

    async def _tick(self) -> None:
        """One iteration of the main loop."""
        now_ms = int(time.time() * 1000)

        # 1. Discover new markets opening
        new_markets = self.polymarket.list_active_markets(
            coins=self.coins, durations=self.durations,
        )
        for market in new_markets:
            self.sessions.add_market(market)
            # TODO: subscribe to this market's asset_ids on the WS

        # 2. Process markets that hit t=60
        for session in self.sessions.get_decision_ready(now_ms):
            await self._make_decision(session)

        # 3. Process markets that resolved
        for session in self.sessions.get_resolved(now_ms):
            self._handle_resolution(session)

        # 4. Cleanup old sessions
        self.sessions.cleanup(now_ms)

    # ── Decision pipeline ──────────────────────────────────────────────────

    async def _make_decision(self, session: MarketSession) -> None:
        """Compute features, predict, decide, place bet."""
        if not self.lr_model or not self.xgb_model:
            logger.error("Models not loaded; skipping decision")
            session.state = SessionState.SKIPPED
            return

        # Compute features
        cross_returns = self._get_cross_coin_returns(session.market.start_ts)
        feats = compute_live_features(session, self.binance.prices, self.history, cross_returns)
        session.features = feats

        X = features_to_array(feats)

        # Predict
        lr_p = float(self.lr_model.predict_proba(X)[:, 1][0])
        xgb_p = float(self.xgb_model.predict_proba(X)[:, 1][0])
        ens_p = (lr_p + xgb_p) / 2
        session.predicted_prob = ens_p

        # Dual-model gate
        if xgb_p < self.thresholds["xgb_t60"] or lr_p < self.thresholds["lr_t75_cond"]:
            session.state = SessionState.SKIPPED
            self.state.log("info", "skipped_gate", {
                "slug": session.market.slug, "lr": lr_p, "xgb": xgb_p,
            })
            return

        # Bandit selection
        if not self.bandit.should_bet(ens_p):
            session.state = SessionState.SKIPPED
            self.state.log("info", "skipped_bandit", {
                "slug": session.market.slug, "ens_p": ens_p,
            })
            return

        # Kelly sizing
        market_price = feats.get("fav_prob", 0.5)
        kelly_stake = self.kelly.compute_kelly_stake(ens_p, market_price)
        if kelly_stake <= 0:
            session.state = SessionState.SKIPPED
            return

        # Liquidity cap
        adj = self.liquidity.adjust_stake(
            kelly_stake=kelly_stake,
            market_price=market_price,
            max_ask_size=feats.get("max_ask_size"),
            traded_volume_60s=feats.get("traded_volume_60s"),
            ask_depth_60_log=feats.get("ask_depth_60"),
            mean_ask_depth=feats.get("mean_ask_depth"),
        )
        final_stake = adj.capped_stake

        if final_stake < 25:
            session.state = SessionState.SKIPPED
            return

        # Choose side
        fav_is_up = market_price > 0.5
        token_id = session.market.up_token_id if fav_is_up else session.market.down_token_id
        side = "Up" if fav_is_up else "Down"

        # Record + place
        bet_id = self.state.record_bet(
            market_slug=session.market.slug,
            coin=session.market.coin,
            duration=session.market.duration,
            predicted_prob=ens_p,
            market_price=market_price,
            stake=final_stake,
            side=side,
            features=feats,
        )
        session.bet_token_id = token_id
        session.bet_stake = final_stake

        if self.paper_trading:
            logger.info(f"[PAPER] Would bet ${final_stake:.0f} on {session.market.slug} {side} @ {market_price:.3f}")
            session.bet_order_id = f"paper_{bet_id}"
            self.state.update_bet_status(bet_id, "filled", session.bet_order_id)
        else:
            try:
                result = self.polymarket.place_market_order(
                    token_id=token_id,
                    side="BUY",
                    size_usd=final_stake,
                )
                session.bet_order_id = result.get("order_id")
                self.state.update_bet_status(bet_id, "filled", session.bet_order_id)
            except Exception as e:
                logger.error(f"Order placement failed: {e}")
                self.state.update_bet_status(bet_id, "failed")
                session.state = SessionState.SKIPPED
                return

        session.state = SessionState.BETTED

    # ── Resolution & online updates ────────────────────────────────────────

    def _handle_resolution(self, session: MarketSession) -> None:
        """Market closed — fetch outcome, compute PnL, update learners."""
        # TODO: query Polymarket for actual resolution
        # For now, paper-trading uses synthetic outcome
        if self.paper_trading:
            session.fav_won = (np.random.random() < (session.predicted_prob or 0.5))

        # Compute realized PnL
        from src.online.adaptive_pipeline import _calc_pnl
        market_price = session.features.get("fav_prob", 0.5) if session.features else 0.5
        pnl = _calc_pnl(session.bet_stake or 0, market_price, session.fav_won or False)
        session.realized_pnl = pnl

        # Persist
        bet_id = self._find_bet_id(session.market.slug)
        if bet_id:
            self.state.resolve_bet(bet_id, session.fav_won or False, pnl)

        # Update online learners
        is_profitable = 1 if pnl > 0 else 0
        self.bandit.update(session.predicted_prob or 0.5, is_profitable)
        self.kelly.update(session.predicted_prob or 0.5, is_profitable, pnl)

        is_error = 0 if is_profitable else 1
        if self.drift.update(is_error):
            logger.warning("Drift detected!")
            self.state.log("warning", "drift_detected", {"slug": session.market.slug})

        # Update history tracker
        if session.features:
            self.history.add(
                session.market.coin,
                total_vol=session.features.get("early_vol", 0) * 5,  # rough estimate
                early_vol=session.features.get("early_vol", 0),
            )

        logger.info(f"Resolved {session.market.slug}: pnl=${pnl:+.2f} won={session.fav_won}")

    def _find_bet_id(self, market_slug: str) -> int | None:
        recent = self.state.get_recent_bets(limit=200)
        for r in recent:
            if r["market_slug"] == market_slug:
                return r["id"]
        return None

    def _get_cross_coin_returns(self, start_ts: int) -> dict[str, float]:
        return {
            coin: self.binance.prices.get_return(coin, start_ts, 60) or 0.0
            for coin in self.coins
        }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--paper", action="store_true", default=True,
                        help="Paper trading mode (no real orders)")
    parser.add_argument("--live", action="store_true",
                        help="Live trading mode (REQUIRES funded wallet)")
    parser.add_argument("--coins", nargs="+", default=["btc", "eth", "sol", "xrp"])
    parser.add_argument("--durations", nargs="+", default=["5m", "15m"])
    parser.add_argument("--models-dir", default="backtest_standalone/backtest_standalone/results")
    parser.add_argument("--state-db", default="data/live_state.sqlite")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    paper = not args.live  # default to paper
    pipeline = LivePipeline(
        coins=args.coins,
        durations=args.durations,
        models_dir=args.models_dir,
        state_db=args.state_db,
        paper_trading=paper,
    )

    asyncio.run(pipeline.run())


if __name__ == "__main__":
    main()
