import polars as pl
import os

print("--- METADATA ---")
meta_df = pl.read_parquet('backtest_standalone/backtest_standalone/data/markets_metadata.parquet')
print(meta_df.schema)
print(meta_df.head(3))

print("\n--- RAW FILES ---")
trade_files = os.listdir('backtest_standalone/backtest_standalone/data/raw/2025-12/trades/')
quote_files = os.listdir('backtest_standalone/backtest_standalone/data/raw/2025-12/quotes/')
print("Trades files:", trade_files[:5])
print("Quotes files:", quote_files[:5])

if trade_files:
    tf = 'backtest_standalone/backtest_standalone/data/raw/2025-12/trades/' + trade_files[0]
    tdf = pl.read_parquet(tf)
    print(f"\n--- TRADE FILE: {trade_files[0]} ---")
    print(tdf.schema)
    print(tdf.head(5))

if quote_files:
    qf = 'backtest_standalone/backtest_standalone/data/raw/2025-12/quotes/' + quote_files[0]
    qdf = pl.read_parquet(qf)
    print(f"\n--- QUOTE FILE: {quote_files[0]} ---")
    print(qdf.schema)
    print(qdf.head(5))
