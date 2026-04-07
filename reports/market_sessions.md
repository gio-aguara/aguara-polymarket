# Market Sessions Reconstruction

## Overview
The raw data for the Aguara Polymarket BTC Prediction System is stored as individual `.parquet` files. The goal is to reconstruct complete market sessions (which encompass both sides of the binary market: "Up" and "Down") from these disparate files.

## File Structure & Mapping
*   **Metadata:** Information about all markets, including their start and end dates, slugs, and resolution details, is stored in `markets_metadata.parquet`.
*   **Raw Data:** Tick-level data (trades and quotes) is partitioned by month (e.g., `data/raw/2025-12/`) and then by type (`trades/` and `quotes/`).
*   **File Naming Convention:** Individual files are named using the pattern `{slug}_{Outcome}.parquet` (e.g., `btc-updown-15m-1764546300_Down.parquet`).
    *   `slug`: A unique identifier matching the `slug` column in `markets_metadata.parquet`.
    *   `Outcome`: "Up" or "Down", indicating the side of the binary market.

## Reconstruction Process
To analyze a complete market session, follow these steps using Polars:

1.  **Extract Metadata:** Use `markets_metadata.parquet` to identify the `slug` of the market you want to analyze and its temporal boundaries (`start_date_us`, `end_date_us`).
2.  **Load Both Sides:** Load the two corresponding parquet files for trades and/or quotes:
    *   `trades/{slug}_Up.parquet`
    *   `trades/{slug}_Down.parquet`
3.  **Concatenate and Sort:**
    *   Concatenate the "Up" and "Down" DataFrames vertically (`pl.concat()`). The data already contains an `outcome` column, which correctly labels the records.
    *   Sort the combined DataFrame chronologically using `timestamp_us` (and `local_timestamp_us` as a secondary sort key if needed).
4.  **Temporal Alignment (t_seconds):** 
    *   Calculate `t_seconds` (time elapsed in the session) by subtracting the market's `start_date_us` (or the timestamp of the first recorded trade if `start_date_us` is unavailable) from the `timestamp_us` of each event.
    *   This normalizes the timeline across different markets, enabling pattern recognition relative to the start/end of the trading window.
