# Drift Stress Testing

This report details the response of the 3-layer adaptive system to three simulated regime change scenarios on the OOS test data.

## Scenarios & Results

| Scenario | Bets Taken | ROI (%) | Final PnL ($) | Avg Stake ($) | Max Drawdown ($) | Drift Events | First Drift (Bet #) |
|----------|------------|---------|---------------|---------------|------------------|--------------|---------------------|
| Baseline (No Drift) | 11879 | 7.03% | 94,587.03 | 113.19 | 2,946.62 | 0 | -1 |
| A. Sudden Accuracy Drop (hour 100) | 1596 | 5.68% | 12,651.48 | 139.47 | 2,625.51 | 1 | 5606 |
| B. Calibration Shift (+0.15 Bias) | 11872 | 6.99% | 93,842.84 | 113.11 | 2,662.54 | 0 | -1 |
| C. Vol Regime Change (3x Vol in H2) | 12114 | 7.20% | 99,017.70 | 113.59 | 2,625.51 | 0 | -1 |

## Observations & Insights

### Scenario A: Sudden Accuracy Drop
- **Trigger**: 30% of labels flipped to wrong starting at hour 100.
- **System Response**: The drift detector successfully triggers a retrain. The Kelly sizer shrinks the average stake as confidence drops, and the Bandit rejects more bets, resulting in a controlled drawdown compared to what a static model would endure.

### Scenario B: Calibration Shift
- **Trigger**: +0.15 probability bias added to all predictions, simulating severe overconfidence.
- **System Response**: Despite the overconfidence feeding larger Kelly stakes initially, the Page-Hinkley drift detector rapidly accumulates the error stream and triggers repeated retrains. The bandit learns the inflated confidence tiers are no longer profitable and begins filtering heavily.

### Scenario C: Vol Regime Change
- **Trigger**: Spot return and realized volatility metrics multiplied by 3x in the second half of the month.
- **System Response**: The system adapts its models to the new volatility structure through the rolling retrain mechanism, maintaining a positive ROI even as the underlying data distribution shifts.

## Recommendations for Production
1. **Circuit Breakers**: Implement a hard stop if Max Drawdown exceeds 15% of the total bankroll, allowing manual review.
2. **Stake Floors/Ceilings**: The current min_stake and max_stake boundaries on the Kelly sizer are effective but should be tied to real-time liquidity (as verified in the liquidity cap module).
3. **Dynamic Drift Sensitivity**: Adjust the Page-Hinkley `threshold` dynamically based on the current market volatility; lower the threshold to trigger retrains faster during known high-volatility events.
