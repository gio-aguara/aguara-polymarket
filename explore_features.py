import polars as pl

print("--- 5m Features ---")
df_5m = pl.read_parquet("backtest_standalone/backtest_standalone/data/features_5m.parquet")
print(df_5m.schema)
print("Row count:", df_5m.shape[0])
if "month" in df_5m.columns:
    print("Months:", df_5m["month"].unique().to_list())

print("\n--- 15m Features ---")
df_15m = pl.read_parquet("backtest_standalone/backtest_standalone/data/features_15m.parquet")
print(df_15m.schema)
print("Row count:", df_15m.shape[0])
if "month" in df_15m.columns:
    print("Months:", df_15m["month"].unique().to_list())
