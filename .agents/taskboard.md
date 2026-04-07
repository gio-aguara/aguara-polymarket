# Taskboard

Agents pick tasks, mark them in-progress, and mark done when complete.
Format: `- [status] Task description @agent`
Status: `[ ]` todo, `[>]` in-progress, `[x]` done

---

## Phase 1: Data Exploration

- [x] Profile parquet files — schema, row counts, time ranges @claude
- [x] Reconstruct market sessions from tick data @gemini
- [x] Identify whale behavior patterns in raw data @gemini
- [x] Document data quality issues (nulls, gaps, anomalies) @claude

## Phase 2: Feature Engineering

- [x] Build temporal features (t_seconds, time_to_close, trading_phase) @claude+gemini
- [x] Build price/position features @claude+gemini
- [x] Build whale signal features @gemini
- [x] Integrate Binance microstructure data @gemini

## Phase 3: Model Training

- [x] Set up walk-forward backtesting framework @claude
- [x] Train XGBoost baseline @claude
- [x] Train LightGBM baseline @gemini
- [x] Compare and select best approach @claude (corrected Gemini's leaky eval)

## Phase 4: Online Learning & Adaptive Strategy

### 4a: Dual-model upgrade + expanded coins
- [x] Swap XGBoost into dual-model strategy (replace sklearn GBT in run_backtest.py) @claude
- [x] Expand 5m backtest to all coins (eth/sol/xrp + new March coins) @gemini

### 4b: Kelly sizing + rolling retrain (Layer 1 & 3)
- [x] Build Kelly criterion stake sizer with rolling calibration tracking @claude
- [x] Build rolling retrain scheduler (daily/weekly with recency-weighted samples) @claude
- [x] Drift detection (ADWIN/Page-Hinkley) to trigger retrains when error rate spikes @gemini

### 4c: Contextual bandit bet selector (Layer 2)
- [x] Implement Thompson sampling bandit per confidence tier @gemini
- [x] Track empirical hit rates by prediction range, learn which ranges to trust @gemini
- [x] Backtest bandit vs fixed-threshold selection on historical data @gemini

### 4d: Integration
- [x] Wire 3-layer system: XGBoost prediction → bandit selection → Kelly sizing @claude
- [x] End-to-end backtest of full adaptive pipeline vs static dual-model @claude

## Phase 5: Feature Expansion & Hyperparameter Tuning

### 5a: Binance spot price features @claude
- [x] Download Binance BTC/ETH/SOL/XRP 1m klines for 2025-12 to 2026-03 @claude
- [x] Build btc_price_at_entry, btc_return_0_60s, btc_vs_strike @claude
- [x] Build btc_realized_vol_1h, btc_momentum_5m @claude

### 5b: Cross-coin & volatility features @claude
- [x] Cross-coin directional agreement from existing quote data @claude
- [x] Volatility regime features (rolling 1h/4h/24h realized vol) @claude

### 5c: Calendar, trader & orderbook features @gemini
- [x] Calendar/event features (trading session, weekend, options expiry) @gemini
- [x] Trader clustering from raw trade_ids (whale fingerprinting) @gemini
- [x] Orderbook depth features beyond top-of-book @gemini

### 5d: Retrain & tune
- [x] Integrate all new features into feature pipeline @claude
- [x] Hyperparameter tuning (XGBoost, Kelly fraction, bandit threshold) @claude
- [x] Migrate build_features.py and run_backtest.py to Polars @gemini
- [x] Full re-backtest with expanded features + tuned params @claude

## Phase 6: Production Readiness

### 6a: Liquidity & validation @claude
- [x] Build liquidity-aware sizer (cap stake at % of orderbook depth) @claude
- [x] Extract real depth from raw quote files (max_ask_size, traded_volume_60s) @claude
- [>] Multi-month validation with liquidity caps @claude

### 6b: Drift stress testing @gemini
- [x] Build drift simulator: synthesize regime changes in test data @gemini
- [x] Test how the adaptive system (Kelly + bandit + drift detector) responds to:
      - Sudden 30% accuracy drop (model degradation)
      - Calibration shift (predictions become biased)
      - Volatility regime change (high-vol → low-vol)
- [x] Document recovery time and max drawdown under each scenario @gemini
- [x] Output: `reports/drift_stress_test.md`

## Phase 7: Chainlink Oracle Edge

### 7a: Chainlink contract integration @claude
- [>] Add web3 client to read Chainlink BTC/USD aggregator on-chain @claude
- [>] Build features: chainlink_price_now, chainlink_age_s, binance_vs_chainlink_bps @claude
- [ ] Backfill historical Chainlink prices for 2025-12 to 2026-03 to retrain models @claude
- [ ] Re-export models with new Chainlink features @claude

### 7b: Multi-source aggregation
- [x] Build exchange fetchers for Coinbase, Kraken, Bitstamp, OKX, Bybit, Gemini @gemini
- [>] Build aggregator and observer for synthetic Chainlink vs Polymarket lag @gemini (Running)
- [ ] Build feature: predicted_chainlink_drift_bps (signed value telling us where next update will go) @claude
- [ ] Validate prediction accuracy: how often does our predicted next update match the real one? @claude+gemini

### 7c: Live integration
- [ ] Wire Chainlink reader into paper_trader.py feature pipeline @claude
- [ ] Add Chainlink contract status to the dashboard (current price, age, deviation from binance) @claude
