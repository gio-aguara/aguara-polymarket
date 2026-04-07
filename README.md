# Aguara

> Polymarket BTC up/down prediction system. Dual-model (LR + XGBoost) with online
> learning (Thompson-sampling bandit, fractional Kelly, drift detector, rolling
> retrain), live oracle aggregator, and a real-time dashboard.

## What it does

1. **Discovers** active Polymarket BTC up/down 5-minute markets via the Gamma API
2. **Streams** sub-second BTC tick data from Binance via WebSocket
3. **Aggregates** a synthetic Chainlink Data Stream median from 6 exchanges
   (Coinbase, Kraken, Bitstamp, OKX, Bybit, Gemini) — Polymarket markets resolve
   against this oracle, so locally approximating it gives us our edge
4. **Reads** the on-chain Chainlink BTC/USD aggregator as an auxiliary signal
5. **Predicts** market profitability with a 63-feature XGBoost + LR ensemble
   that gets retrained on accumulated live outcomes
6. **Decides** with a 4-stage gate: dual-model → bandit → Kelly → liquidity cap
7. **Falls back** to a pure-momentum heuristic when the model is unsure
8. **Resolves** bets by polling the Gamma API and computes realized P&L
9. **Learns** from each outcome (bandit posteriors, Kelly calibration, drift, rolling retrain)
10. **Displays** everything live in a dashboard at `http://localhost:8501`

## Architecture

```
┌──────────────────┐    ┌──────────────────┐    ┌──────────────────┐
│  Binance WS      │    │ Polymarket REST  │    │  6 exchanges     │
│  (sub-second     │    │  Gamma + CLOB    │    │  (synthetic CL)  │
│   ticks)         │    │  + data-api      │    │                  │
└────────┬─────────┘    └────────┬─────────┘    └────────┬─────────┘
         │                       │                       │
         ▼                       ▼                       ▼
   ┌──────────────────────────────────────────────────────────┐
   │              src/live/paper_trader.py                    │
   │   discover → poll quotes → fetch trades → compute        │
   │   features → predict → bandit → Kelly → liquidity cap    │
   │   → record bet → resolve → online learner updates        │
   └────────────────────┬─────────────────────────────────────┘
                        │
                        ▼
                ┌────────────────┐         ┌──────────────────────┐
                │ live_state     │ ◄─────► │  src/api/server.py   │
                │ (SQLite)       │         │  FastAPI + dashboard │
                └────────────────┘         │  http://localhost:8501│
                                           └──────────────────────┘
```

## Quick start (local)

```bash
python -m venv venv
source venv/bin/activate           # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Start the dashboard backend
python -m src.api.server &

# Start the live paper trader
python -m src.live.paper_trader --coins btc --durations 5m --poll 1.5 &

# Open the dashboard
xdg-open http://localhost:8501       # macOS: open ...
```

## Production deployment

See [DEPLOY.md](DEPLOY.md) for the Docker Compose setup. TL;DR:

```bash
docker-compose up -d
docker-compose logs -f trader
```

## Repository layout

```
src/
├── api/                      FastAPI dashboard backend
│   ├── server.py             routes
│   └── static/               HTML/CSS/JS dashboard
├── live/                     real-time pipeline
│   ├── paper_trader.py       main orchestrator
│   ├── binance_client.py     Binance WebSocket + tick buffer
│   ├── polymarket_client.py  Gamma + CLOB + data-api
│   ├── chainlink_client.py   on-chain aggregator (web3)
│   ├── chainlink_synthetic.py multi-exchange median
│   ├── exchange_fetchers.py  REST clients for 6 exchanges
│   ├── live_features.py      feature computation
│   ├── market_session.py     per-market lifecycle
│   ├── state_store.py        SQLite persistence
│   └── polymarket_observer.py research data collector
├── online/                   online learning
│   ├── bandit_selector.py    Thompson sampling
│   ├── kelly_sizer.py        fractional Kelly + calibration
│   ├── liquidity_sizer.py    depth-aware stake cap
│   ├── drift_detector.py     Page-Hinkley
│   └── rolling_retrain.py    XGBoost rolling retrain
├── features/                 offline feature engineering
├── models/                   training scripts
└── data/                     downloaders (Binance klines, Chainlink rounds)

backtest_standalone/          original offline backtest (research)
.agents/                      multi-agent coordination (Claude + Gemini)
data/                         runtime SQLite + (gitignored) generated data
reports/                      analysis outputs
```

## Strategy

The alpha thesis is that **Polymarket BTC up/down markets resolve against
Chainlink Data Streams**, but Polymarket traders mostly watch **Binance**, which
moves in milliseconds. The lag between Binance and the actual resolution oracle
is the edge. We:

- Track Binance with sub-second WebSocket ticks
- Approximate the Chainlink Data Stream price locally (median of 6 exchanges)
- Predict market profitability with a model trained on entry-window microstructure
- Size bets via fractional Kelly with rolling calibration adjustment
- Cap stakes by available orderbook depth
- Fall back to a pure-momentum heuristic when the model is unsure

See [PROJECT.md](PROJECT.md) for the full strategy writeup.

## Reports

- [`reports/phase5_results.md`](reports/phase5_results.md) — model + feature
  expansion results (AUC 0.81 on 5m, +19.6% ROI in March 2026 OOS backtest)
- [`reports/model_comparison.md`](reports/model_comparison.md) — XGBoost vs
  LightGBM vs sklearn GBT
- [`reports/drift_stress_test.md`](reports/drift_stress_test.md) — adaptive
  pipeline response to 3 simulated regime changes
- [`reports/data_profile.md`](reports/data_profile.md) — raw parquet profiling

## Caveats

- The live edge is real but small. Backtest ROI numbers (+19% on 5m) come from
  walk-forward on historical data — live performance depends on Binance/Chainlink
  divergence dynamics that can change at any time.
- Liquidity-aware sizing caps real stakes well below the unconstrained Kelly
  recommendation. Realistic per-month P&L is much smaller than the unconstrained
  backtest suggests.
- The model is sensitive to training/serving feature skew. The heuristic
  fallback is robust but conservative.

## License

Private. All rights reserved.
