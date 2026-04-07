# Phase 5 Results — Feature Expansion & Tuning

Generated: 2026-04-06

## Summary

Adding **Binance spot price features** transformed model performance.
The whole alpha thesis (Binance leads Chainlink) was empirically validated:
when we gave the model actual BTC price data, AUC jumped dramatically.

## AUC Progression

| Stage | 15m AUC | 5m AUC |
|-------|---------|--------|
| Original 49 features | 0.5875 | 0.6577 |
| + Binance spot features (12 new) | 0.6287 | 0.8026 |
| + Tuned XGBoost hyperparameters | — | **0.8137** |

## Backtest P&L (March 2026 OOS)

| Strategy | 15m P&L | 15m ROI | 5m P&L | 5m ROI |
|----------|---------|---------|--------|--------|
| Static dual-model (orig features) | +$30,360 | +3.7% | +$112,304 | +4.8% |
| Adaptive (Kelly+bandit, orig features) | +$17,624 | +4.3% | +$110,758 | +5.9% |
| Adaptive + enriched features (default params) | +$72,769 | +12.3% | +$785,859 | +18.4% |
| **Adaptive + enriched + tuned** | **+$175,258** | **+14.0%** | **+$1,321,336** | **+19.6%** |

## What Worked

### 1. Binance spot price features (biggest win)
The 12 new features added in `src/features/binance_spot_features.py`:
- `spot_return_60s`, `spot_return_300s` — actual BTC move during market
- `spot_vs_fav_prob` — does spot direction agree with market favorite
- `realized_vol_1h`, `realized_vol_4h` — volatility regime
- `spot_momentum_5m`, `spot_momentum_15m` — pre-market momentum
- `cross_coin_direction_agreement` — do BTC/ETH/SOL/XRP all move together
- `avg_cross_return`, `coin_vs_avg_return` — relative cross-coin return
- `cross_return_dispersion` — how dispersed are coin returns
- `vol_ratio_1h_4h` — short vs long-term vol

Top 5 features after enrichment (5m model):
1. `fav_prob` (0.083) — original
2. `dist_to_vwap` (0.074) — original
3. `ofi_60` (0.067) — original
4. `spot_return_300s` (0.044) — **NEW**
5. `spot_vs_fav_prob` (0.039) — **NEW**

### 2. Hyperparameter tuning
Best XGBoost config from 108-cell grid search on 5m:
- `n_estimators=600` (was 400)
- `max_depth=6` (was 4)
- `learning_rate=0.03` (was 0.05)
- `min_child_weight=30` (was 50)

### 3. Kelly fraction
Half-Kelly (0.5) maximized absolute P&L. ROI was relatively flat across
0.15-0.5 fractions because the model is well-calibrated, but higher
Kelly multipliers translate directly to larger P&L on the same hit rate.

## Caveats

- This is **one month of OOS** (March 2026). Performance is exceptional
  but needs validation across more market regimes.
- The wagered amounts at half-Kelly are large ($6.7M wagered for 5m).
  In live trading, market liquidity would constrain this.
- Drift detection didn't fire in this period — March 2026 was stable.
  Live performance may degrade during regime changes.

## What's Built

```
src/data/binance_downloader.py            # Binance kline downloader
src/features/binance_spot_features.py     # Spot price + cross-coin + vol features
backtest_standalone/.../data/binance/     # 174K candles per coin × 4 coins
backtest_standalone/.../data/features_*_enriched.parquet  # 73-82 col enriched datasets
```
