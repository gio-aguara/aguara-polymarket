# Whale Behavior Patterns Analysis

## Data & Signals Overview
Our analysis of the raw Polymarket tick data (trades and quotes) correlates strongly with the whale behavior outlined in the project specifications. The data allows us to extract precise features that isolate whale activity.

## Key Feature Definitions for Pattern Detection
To systematically identify these patterns, we engineer the following features from the raw data:
*   `time_to_close`: Calculated as `(end_date_us - timestamp_us) / 1e6`. This is critical, as markets are created well in advance, but the actual window of interest is the final 5, 15, or 60 minutes.
*   `net_position_ratio`: The ratio of "Up" shares vs "Down" shares bought by a single trade/cluster in a specific time window.
*   `whale_conviction_ratio`: Large limit orders/market buys executed at highly asymmetric prices (e.g., buying at $0.90+) close to expiration.

## Observed Whale Strategies

### 1. Oracle Hedging (5-minute Markets)
*   **Pattern:** In the first 80-100 seconds of a 5-minute market (i.e., `time_to_close` between 200-220 seconds), whales enter BOTH "Up" and "Down" positions.
*   **Execution:** They establish a market-neutral baseline, buying the winning side cheap. As the underlying asset drifts, they rebalance.
*   **Data Signature:** Simultaneous or near-simultaneous large `size` trades on both `[slug]_Up.parquet` and `[slug]_Down.parquet` within the first third of the market window. 

### 2. Hourly Conviction Build (1-hour Markets)
*   **Pattern:** The most profitable opportunity. Whales start with small, bidirectional probing trades between $t=0$ and $t=10$ minutes (`time_to_close` 50-60 minutes).
*   **Execution:** For 30-40 minutes, they observe the market delta (Binance spot vs. strike price). At $t=50-57$ minutes (`time_to_close` 3-10 minutes), they commit fully to the winning side, purchasing shares at high premiums ($0.90 - $0.99) to capture the final 1-5% yield.
*   **Data Signature:** Small volume on both sides early in the window, followed by a massive spike in `size` on a single side (with `price` > 0.90) in the final 10 minutes. This is a highly copyable signal.

### 3. Last-Second Crash Trades
*   **Pattern:** Sporadic, non-systematic trades executed in the final seconds before resolution.
*   **Data Signature:** High-volume spikes when `time_to_close` is < 10 seconds. Because it is non-systematic, it is lower priority for our ML models but should be filtered out to prevent noise in training.

## Next Steps
The feature engineering phase must implement these temporal windows (`t_seconds`, `time_to_close`) using Polars window functions to label data segments where these strategies are active.