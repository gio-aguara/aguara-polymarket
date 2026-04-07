import polars as pl

def build_trader_features(df_trades: pl.DataFrame) -> pl.DataFrame:
    """
    Build trader clustering and whale fingerprinting features from raw trades.
    Requires `trade_id`, `market_id`, `coin`, `size`, `t_seconds` in df_trades.
    """
    df = _cast_columns(df_trades)
    
    # Filter to first 60 seconds for early features
    early_trades = df.filter(pl.col("t_seconds") <= 60)
    
    if early_trades.height == 0:
        # Return empty features if no early trades
        schema = {
            "market_id": pl.String,
            "n_unique_traders": pl.Int32,
            "top_trader_volume_pct": pl.Float64,
            "repeat_trader_ratio": pl.Float64
        }
        return pl.DataFrame(schema=schema)
    
    # 1. n_unique_traders
    traders_count = early_trades.group_by("market_id").agg(
        pl.col("trade_id").n_unique().alias("n_unique_traders")
    )
    
    # 2. top_trader_volume_pct
    trader_volumes = early_trades.group_by(["market_id", "trade_id"]).agg(
        pl.col("size").sum().alias("trader_vol")
    )
    
    market_volumes = trader_volumes.group_by("market_id").agg(
        pl.col("trader_vol").max().alias("top_trader_vol"),
        pl.col("trader_vol").sum().alias("total_market_vol")
    )
    
    top_trader = market_volumes.with_columns(
        (pl.col("top_trader_vol") / (pl.col("total_market_vol") + 1e-9)).alias("top_trader_volume_pct")
    ).select(["market_id", "top_trader_volume_pct"])
    
    # 3. repeat_trader_ratio (needs chronological processing per coin)
    # This is more complex to do statelessly. We assume this function is called 
    # either on a batch of markets or we pass historical state.
    # For a batch dataframe:
    # We find for each market the set of traders.
    # Then we join with the previous market's set of traders for the same coin.
    market_traders = early_trades.group_by(["coin", "start_ts", "market_id"]).agg(
        pl.col("trade_id").unique().alias("traders")
    ).sort(["coin", "start_ts"])
    
    # Shift traders list by 1 within each coin
    market_traders = market_traders.with_columns(
        pl.col("traders").shift(1).over("coin").alias("prev_traders")
    )
    
    # Calculate intersection size / current size
    # Using list intersection in polars
    market_traders = market_traders.with_columns(
        pl.col("traders").list.set_intersection(pl.col("prev_traders")).list.len().alias("repeat_traders_count"),
        pl.col("traders").list.len().alias("current_traders_count")
    )
    
    repeat_ratio = market_traders.with_columns(
        pl.when(pl.col("current_traders_count") > 0)
        .then(pl.col("repeat_traders_count") / pl.col("current_traders_count"))
        .otherwise(0.0).alias("repeat_trader_ratio")
    ).select(["market_id", "repeat_trader_ratio"])
    
    # Join all features
    features = traders_count.join(top_trader, on="market_id", how="left") \
                            .join(repeat_ratio, on="market_id", how="left")
    
    return features.fill_null(0.0)

def _cast_columns(df: pl.DataFrame) -> pl.DataFrame:
    if "size" in df.columns and df.schema["size"] == pl.String:
        df = df.with_columns(pl.col("size").cast(pl.Float64))
    return df
