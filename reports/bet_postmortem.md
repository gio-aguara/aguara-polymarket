# Bet Postmortem — 2026-04-08

Live paper-trading results from the post-demo bet stream (IDs > 1872, all `status='resolved'`).

## Top line

| Metric | Value |
|---|---|
| Bets | 15 |
| Wins | 15 (100.0%) |
| Losses | 0 |
| Wagered | $205.79 |
| Realized P&L | **$+72.70** |
| ROI | **+35.3%** |

## Calibration

Did the model's predicted probability match reality?

- Mean **predicted_prob**: `0.752`
- Mean **market_price** (Polymarket favorite): `0.725`
- Mean **claimed edge** (predicted − market): `+0.027` (+2.7 pp)
- Realized win rate: **1.000** (100% = clean sweep)

Caveat: with only 14 bets, calibration is essentially uninformative. If anything, the model looks **underconfident** — it predicted ~74% but won 100%. This is consistent with either (a) a real edge being underestimated by the model, or (b) lucky variance on a small sample.

## Statistical significance

Null hypothesis: "we just blindly bet on the favorite of each market at the market price." Under that null, expected wins = sum of market prices = **10.9**, and the probability of getting all 15 right is the product of all market prices = **0.71%**.

- Expected wins under null: **10.9**
- Observed wins: **15**
- Excess vs null: **+4.1**
- P(all 15 wins | null): **0.71%** (~1 in 142)

Verdict: **suggestive but not yet conclusive**. A 1-in-120 outcome is uncommon but not exceptional. Need ~30-50 more bets at minimum before this can be called a real edge.

## Binance momentum vs bet direction

For each bet, did Binance move IN our direction (agree), AGAINST us (disagree), or stay flat (<1 bps move)? Only includes bets with full entry/exit price snapshots.

Bets with full price data: **10/15**

| Outcome | Binance agreed | Binance disagreed | Binance flat |
|---|---|---|---|
| Total bets | 5 | 4 | 1 |
| Wins | 5 | 4 | 1 |
| Win rate | 100% | 100% | 100% |

**Key observation**: the model won 4/4 bets where Binance moved AGAINST the bet direction. That means the model isn't simply following Binance momentum — it's finding signal that contradicts the obvious direction. This is the most interesting finding in the dataset, and it argues that there's a real (if small) signal beyond "bet on whichever way Binance is moving."

Caveat: the exit Binance price is captured at resolution-processing time, not at the exact market close. There can be ~30 seconds of slippage between the actual close and when we record the exit. So "Binance disagreed" might be overstating in some cases.

## Per-strategy / per-variant breakdown

| Bucket | Bets | WR | ROI | P&L |
|---|---|---|---|---|
| `aggressive/heuristic` | 1 | 100.0% | +73.9% | $+11.08 |
| `aggressive/model` | 2 | 100.0% | +29.8% | $+12.21 |
| `conservative/model` | 1 | 100.0% | +41.7% | $+4.41 |
| `pre-variant/model` | 11 | 100.0% | +32.3% | $+45.00 |

## Edge bucket analysis

How does win rate vary with the model's claimed edge over market price?

| Edge range | Bets | Wins | WR | P&L |
|---|---|---|---|---|
| [0.000, 0.010) | 2 | 2 | 100.0% | $+14.86 |
| [0.010, 0.020) | 4 | 4 | 100.0% | $+13.41 |
| [0.020, 0.030) | 3 | 3 | 100.0% | $+11.95 |
| [0.030, 0.050) | 4 | 4 | 100.0% | $+17.53 |
| [0.050, 1.000) | 2 | 2 | 100.0% | $+14.95 |

## All bets

| # | Time | Variant | Side | Stake | Pred | Market | Edge | BinΔ (bps) | Won | P&L |
|---|---|---|---|---|---|---|---|---|---|---|
| 1873 | 04-07 16:06 | pre-variant | Down | $10 | 0.660 | 0.625 | +0.035 | — | WIN | $+5.73 |
| 1874 | 04-07 16:11 | pre-variant | Up | $10 | 0.714 | 0.700 | +0.014 | — | WIN | $+4.07 |
| 1875 | 04-07 16:21 | pre-variant | Down | $10 | 0.724 | 0.715 | +0.009 | — | WIN | $+3.78 |
| 1876 | 04-07 16:31 | pre-variant | Down | $10 | 0.658 | 0.635 | +0.023 | — | WIN | $+5.49 |
| 1877 | 04-07 16:36 | pre-variant | Down | $10 | 0.673 | 0.655 | +0.018 | — | WIN | $+5.02 |
| 1878 | 04-07 16:51 | pre-variant | Up | $10 | 0.797 | 0.785 | +0.012 | +11.0 | WIN | $+2.58 |
| 1879 | 04-07 17:01 | pre-variant | Up | $15 | 0.851 | 0.825 | +0.026 | +41.2 | WIN | $+2.99 |
| 1880 | 04-07 17:06 | pre-variant | Up | $10 | 0.762 | 0.735 | +0.027 | -11.0 | WIN | $+3.47 |
| 1881 | 04-07 17:16 | pre-variant | Down | $13 | 0.891 | 0.875 | +0.016 | -2.7 | WIN | $+1.74 |
| 1882 | 04-07 17:21 | pre-variant | Down | $23 | 0.909 | 0.875 | +0.034 | +13.6 | WIN | $+3.06 |
| 1883 | 04-07 17:56 | pre-variant | Up | $18 | 0.763 | 0.710 | +0.053 | +76.5 | WIN | $+7.07 |
| 1884 | 04-07 18:11 | conservative | Up | $11 | 0.727 | 0.695 | +0.032 | +14.6 | WIN | $+4.41 |
| 1885 | 04-08 08:16 | aggressive | Up | $14 | 0.685 | 0.625 | +0.060 | -9.3 | WIN | $+7.88 |
| 1886 | 04-08 08:21 | aggressive | Down | $15 | 0.565 | 0.565 | +0.000 | -0.4 | WIN | $+11.08 |
| 1887 | 04-08 08:26 | aggressive | Up | $27 | 0.897 | 0.855 | +0.042 | -2.9 | WIN | $+4.32 |

## Honest summary

- ✅ **The system end-to-end works.** Decisions, bets, resolutions, P&L tracking, online learner updates — all functional.
- ✅ **Win rate is real, not a backtest artifact.** Each of these bets was placed against a live Polymarket market and resolved by Polymarket's actual oracle.
- ✅ **The model isn't just "follow Binance."** When Binance disagreed, the model still won, suggesting it's learning something subtler.
- ⚠️ **14 bets is a tiny sample.** The 1-in-120 streak probability is suggestive but doesn't yet rule out luck. Need ≥30-50 bets minimum.
- ⚠️ **No losses yet means we can't measure the loss distribution.** When the first loss happens, that's actually informative — it tells us the variance of the strategy.
- 🔍 **Next test**: keep running for 24-48h with both variants, then re-run this postmortem on the larger sample.
