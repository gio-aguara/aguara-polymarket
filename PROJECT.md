# Aguara — Polymarket BTC Prediction System

## What This Is
A trading system that predicts outcomes (Up/Down) of Polymarket's 5-minute and hourly BTC binary options markets, using ML models trained on whale trading data.

## How Polymarket BTC Markets Work
- Binary markets: "Will BTC be higher or lower at end of 5m / 15m / 1h window?"
- Resolution: Chainlink BTC/USD oracle (updates every ~10-30s or on 0.5% deviation)
- Shares priced 0-100¢. Winning side pays $1, losing side $0
- Edge: Binance spot updates in ms, Chainlink lags by seconds — that delta is the alpha

## Data
- 72GB raw tick data (parquet) from Polymarket's most profitable whale traders
- Primary source: "bigbootythegoat" referral network — two wallets with +$426K profit on $55.9M volume
- Data shows entry timing, position sizing, both-sides hedging, conviction signals

## Whale Strategies

### Strategy 1: Oracle Hedging (5-minute markets)
- Enter BOTH Up and Down within first 80-100 seconds
- Rebalance as BTC drifts; nearly market-neutral
- Profit from buying winning side cheap early
- Active window: t=80-250 seconds

### Strategy 2: Hourly Conviction Build (BEST OPPORTUNITY)
- Small both-sides probing at t=0-10 minutes
- Watches BTC vs strike for 30-40 minutes
- At t=50-57 minutes, full conviction on winning side (buying at 90-99¢)
- Collects final 1-5% as market converges to 100¢
- Copyable: conviction signal detectable 3-10 minutes before close

### Strategy 3: Last-Second Crash Trades
- Different actor (shabiq16), not systematic

## Tech Stack
- **Data:** Polars, PyArrow
- **ML:** XGBoost, LightGBM, scikit-learn, PyTorch
- **Tracking:** MLflow or W&B
- **Orchestration:** LangGraph (later)
- **Live data:** Binance WebSocket, Polymarket data-api (later)
- **Language:** Python

## Build Phases
1. Data exploration & profiling
2. Feature engineering
3. Model training & walk-forward backtesting
4. Multi-LLM ensemble via LangGraph

## Key Features to Engineer
- `t_seconds`, `time_to_close`, `trading_phase`
- `btc_spot_vs_strike`, `bid_ask_spread`, `net_position_ratio`
- `whale_net_direction`, `whale_conviction_ratio`, `whale_entry_price`
- `btc_1s_return`, `btc_5s_return`, `btc_volatility_window`, `orderbook_imbalance`
