import polars as pl

def extract_whale_signals(df: pl.DataFrame, duration_minutes: int) -> pl.DataFrame:
    """
    Extract whale signal features from market session trade data.
    
    Identifies patterns like oracle hedging (t=80-250s) and conviction build
    (t=50-57min for 1h markets).
    """
    df = _cast_columns(df)
    df = _calc_net_direction(df)
    df = _calc_oracle_hedging(df)
    df = _calc_conviction_features(df, duration_minutes)
    
    return df

def _cast_columns(df: pl.DataFrame) -> pl.DataFrame:
    if "price" in df.columns and df.schema["price"] == pl.String:
        df = df.with_columns(pl.col("price").cast(pl.Float64))
    if "size" in df.columns and df.schema["size"] == pl.String:
        df = df.with_columns(pl.col("size").cast(pl.Float64))
    return df

def _calc_net_direction(df: pl.DataFrame) -> pl.DataFrame:
    df = df.with_columns(
        pl.when(pl.col("outcome") == "Up").then(pl.col("size")).otherwise(-pl.col("size")).alias("signed_size")
    )
    return df.with_columns(
        pl.col("signed_size").sum().over("market_id").alias("whale_net_direction")
    )

def _calc_oracle_hedging(df: pl.DataFrame) -> pl.DataFrame:
    hedging_condition = (pl.col("t_seconds") >= 80) & (pl.col("t_seconds") <= 250)
    
    df = df.with_columns(
        pl.when(hedging_condition & (pl.col("outcome") == "Up")).then(pl.col("size")).otherwise(0).alias("hedge_up_vol"),
        pl.when(hedging_condition & (pl.col("outcome") == "Down")).then(pl.col("size")).otherwise(0).alias("hedge_down_vol")
    )
    
    return df.with_columns(
        (pl.col("hedge_up_vol").sum().over("market_id") / (pl.col("hedge_down_vol").sum().over("market_id") + 1e-9)).alias("oracle_hedge_ratio")
    ).drop(["hedge_up_vol", "hedge_down_vol"])

def _calc_conviction_features(df: pl.DataFrame, duration_minutes: int) -> pl.DataFrame:
    if duration_minutes == 60:
        conviction_condition = (pl.col("t_seconds") >= 3000) & (pl.col("t_seconds") <= 3420) & (pl.col("price") > 0.90)
    else:
        conviction_condition = (pl.col("t_seconds") >= (duration_minutes * 60 - 60)) & (pl.col("price") > 0.90)
        
    df = df.with_columns(
        pl.when(conviction_condition).then(pl.col("size")).otherwise(0).alias("conviction_volume")
    )
    
    df = df.with_columns(
        (pl.col("conviction_volume").sum().over("market_id") / (pl.col("size").sum().over("market_id") + 1e-9)).alias("whale_conviction_ratio"),
        pl.when(conviction_condition).then(pl.col("price")).otherwise(None).mean().over("market_id").alias("whale_entry_price")
    )
    
    return df.drop(["conviction_volume"])
