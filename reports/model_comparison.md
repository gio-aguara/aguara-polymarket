# Model Comparison — Walk-Forward Backtest

Generated: 2026-04-06

## Methodology

All models evaluated using **expanding-window walk-forward** backtesting (ADR-002).
Target: `is_profitable` (binary). Features: curated 49-feature set from `FEATURE_COLS`
(excludes target-derived columns to prevent data leakage).

- **15m markets**: 3 folds (Dec->Jan, Dec+Jan->Feb, Dec+Jan+Feb->Mar). 42,511 total markets, 4 coins.
- **5m markets**: 1 fold (Feb->Mar). 48,897 total markets. Only 2 months available.

> **Note on Gemini's earlier results**: The initial comparison showed AUC ~1.0 across all models.
> This was due to data leakage — using `up_won` as target with all columns (including `pnl`,
> `is_profitable`, `fav_won` which are derived from `up_won`). The results below use the
> correct curated feature set.

## Results

### 15m Markets (3-fold expanding window)

| Model | Mean AUC | Mean Brier | Mean ECE |
|-------|----------|------------|----------|
| **XGBoost** | **0.5875** | **0.2298** | **0.0234** |
| LightGBM | 0.5858 | 0.2305 | 0.0252 |
| Sklearn GBT | 0.5854 | 0.2307 | 0.0271 |

### 5m Markets (1 fold: Feb -> Mar)

| Model | AUC | Brier | ECE |
|-------|-----|-------|-----|
| **XGBoost** | **0.6577** | **0.1960** | 0.0271 |
| Sklearn GBT | 0.6560 | 0.1965 | 0.0282 |
| LightGBM | 0.6547 | 0.1965 | **0.0243** |

### Comparison with existing backtest (run_backtest.py)

The existing pipeline uses sklearn GBT + LogReg dual-model with tiered betting:
- 15m: LogReg AUC=0.604, GBT AUC=0.584, dual-model ROI=+3.5%
- 5m (BTC only): LogReg AUC=0.654, GBT AUC=0.631, dual-model ROI=+4.8%

Our new XGBoost results are comparable — the existing LogReg actually outperforms
on 15m (0.604 vs 0.588), suggesting that the dual-model approach and LogReg's
calibration properties add value beyond raw AUC.

## Analysis

1. **All models perform similarly** — the spread between best and worst is <0.003 AUC.
   The feature set is doing most of the work, not the model choice.

2. **5m markets are more predictable** than 15m (AUC 0.66 vs 0.59). This aligns with
   the existing backtest findings. Likely because 5m markets have tighter resolution windows
   and more exploitable oracle lag.

3. **XGBoost edges out** on both durations by a small margin in AUC and Brier score.
   LightGBM has slightly better calibration (lower ECE) on 5m.

4. **The existing dual-model approach** (LogReg + GBT with tiered betting) likely
   outperforms any single model. The LogReg provides calibrated probabilities while
   GBT captures nonlinear patterns.

## Recommendation

- **Primary model**: XGBoost (marginal AUC advantage, good feature importance)
- **Ensemble approach**: Keep the dual-model strategy from run_backtest.py —
  LogReg + XGBoost instead of LogReg + sklearn GBT
- **Next steps**: Hyperparameter tuning, feature selection, and testing the
  dual-model tiered strategy with XGBoost replacing sklearn GBT

## Hyperparameters Used

All models used comparable settings for fair comparison:
- `n_estimators`: 400
- `max_depth`: 4
- `learning_rate`: 0.05
- `min_samples/child`: 50
- `subsample`: 0.8
