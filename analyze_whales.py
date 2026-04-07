import polars as pl

meta = pl.read_parquet('backtest_standalone/backtest_standalone/data/markets_metadata.parquet')

slug = 'btc-updown-15m-1764546300'
event_meta = meta.filter(pl.col("slug") == slug)
print("--- EVENT META ---")
print(event_meta.select(['slug', 'start_date_us', 'end_date_us']))

td_down = pl.read_parquet(f'backtest_standalone/backtest_standalone/data/raw/2025-12/trades/{slug}_Down.parquet')
td_up = pl.read_parquet(f'backtest_standalone/backtest_standalone/data/raw/2025-12/trades/{slug}_Up.parquet')

td_down = td_down.with_columns(pl.lit("Down").alias("outcome_file"))
td_up = td_up.with_columns(pl.lit("Up").alias("outcome_file"))
trades = pl.concat([td_down, td_up])

trades = trades.sort("timestamp_us")

start_time = event_meta['start_date_us'][0]
if start_time is None:
    start_time = trades['timestamp_us'].min()

trades = trades.with_columns(
    ((pl.col("timestamp_us") - start_time) / 1e6).alias("t_seconds"),
    pl.col("size").cast(pl.Float64),
    pl.col("price").cast(pl.Float64)
)

print("\n--- LARGEST 5 TRADES ---")
print(trades.sort("size", descending=True).head(5).select(['t_seconds', 'outcome', 'side', 'price', 'size']))

print("\n--- TRADES IN FIRST 100 SECONDS (ORACLE HEDGING?) ---")
early = trades.filter(pl.col("t_seconds") <= 100)
print(f"Count: {early.shape[0]}, Volume: {early['size'].sum()}")

print("\n--- TRADES OVER TIME ---")
# bucket by minute
trades = trades.with_columns(
    (pl.col("t_seconds") / 60).cast(pl.Int32).alias("t_minutes")
)
vol_by_min = trades.group_by("t_minutes").agg(
    pl.col("size").sum().alias("volume"),
    pl.col("price").mean().alias("avg_price")
).sort("t_minutes")
print(vol_by_min)

print("\n--- BUY/SELL IMBALANCE ---")
imbalance = trades.group_by(["t_minutes", "outcome_file", "side"]).agg(
    pl.col("size").sum().alias("volume")
).sort(["t_minutes", "outcome_file", "side"])
print(imbalance)
