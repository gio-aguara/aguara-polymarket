import polars as pl

def build_price_position_features(df: pl.DataFrame) -> pl.DataFrame:
    """
    Build price and position features for the trading session.
    """
    df = _cast_columns(df)
    df = _calculate_spread(df)
    df = _calculate_net_position(df)
    df = _calculate_spot_vs_strike(df)
    df = _calculate_depth_features(df)
    return df

def _cast_columns(df: pl.DataFrame) -> pl.DataFrame:
    if "price" in df.columns and df.schema["price"] == pl.String:
        df = df.with_columns(pl.col("price").cast(pl.Float64))
    if "size" in df.columns and df.schema["size"] == pl.String:
        df = df.with_columns(pl.col("size").cast(pl.Float64))
    if "bid_price" in df.columns and df.schema["bid_price"] == pl.String:
        df = df.with_columns(pl.col("bid_price").cast(pl.Float64))
    if "ask_price" in df.columns and df.schema["ask_price"] == pl.String:
        df = df.with_columns(pl.col("ask_price").cast(pl.Float64))
    if "bid_size" in df.columns and df.schema["bid_size"] == pl.String:
        df = df.with_columns(pl.col("bid_size").cast(pl.Float64))
    if "ask_size" in df.columns and df.schema["ask_size"] == pl.String:
        df = df.with_columns(pl.col("ask_size").cast(pl.Float64))
    return df

def _calculate_spread(df: pl.DataFrame) -> pl.DataFrame:
    if "bid_price" in df.columns and "ask_price" in df.columns:
        df = df.with_columns(
            (pl.col("ask_price") - pl.col("bid_price")).alias("bid_ask_spread")
        )
    else:
        df = df.with_columns(pl.lit(None).cast(pl.Float64).alias("bid_ask_spread"))
    return df

def _calculate_net_position(df: pl.DataFrame) -> pl.DataFrame:
    if "outcome" in df.columns and "size" in df.columns:
        df = df.with_columns(
            pl.when(pl.col("outcome") == "Up").then(pl.col("size")).otherwise(0).alias("up_size"),
            pl.when(pl.col("outcome") == "Down").then(pl.col("size")).otherwise(0).alias("down_size")
        )
        
        entry_cond = pl.col("t_seconds") <= 60 if "t_seconds" in df.columns else pl.lit(True)
        
        df = df.with_columns(
            pl.when(entry_cond).then(pl.col("up_size")).otherwise(0).sum().over("market_id").alias("total_up_entry"),
            pl.when(entry_cond).then(pl.col("down_size")).otherwise(0).sum().over("market_id").alias("total_down_entry")
        )
        
        df = df.with_columns(
            (pl.col("total_up_entry") / (pl.col("total_down_entry") + 1e-9)).alias("net_position_ratio")
        ).drop(["up_size", "down_size", "total_up_entry", "total_down_entry"])
    else:
        df = df.with_columns(pl.lit(None).cast(pl.Float64).alias("net_position_ratio"))
    return df

def _calculate_spot_vs_strike(df: pl.DataFrame) -> pl.DataFrame:
    df = df.with_columns(
        pl.lit(None).cast(pl.Float64).alias("btc_spot_vs_strike")
    )
    return df

def _calculate_depth_features(df: pl.DataFrame) -> pl.DataFrame:
    if "bid_size" in df.columns and "ask_size" in df.columns:
        cond_0_60 = pl.col("t_seconds") <= 60 if "t_seconds" in df.columns else pl.lit(True)
        cond_0_30 = pl.col("t_seconds") <= 30 if "t_seconds" in df.columns else pl.lit(True)
        cond_30_60 = (pl.col("t_seconds") > 30) & (pl.col("t_seconds") <= 60) if "t_seconds" in df.columns else pl.lit(True)
        
        df = df.with_columns([
            pl.when(cond_0_60).then(pl.col("bid_size")).otherwise(0).sum().over("market_id").alias("total_bid_60"),
            pl.when(cond_0_60).then(pl.col("ask_size")).otherwise(0).sum().over("market_id").alias("total_ask_60"),
            pl.when(cond_0_60).then(pl.col("bid_size")).otherwise(0).max().over("market_id").alias("max_bid_60"),
            pl.when(cond_0_60).then(pl.col("ask_size")).otherwise(0).max().over("market_id").alias("max_ask_60"),
            pl.when(cond_0_30).then(pl.col("bid_size")).otherwise(0).sum().over("market_id").alias("total_bid_30"),
            pl.when(cond_0_30).then(pl.col("ask_size")).otherwise(0).sum().over("market_id").alias("total_ask_30"),
            pl.when(cond_30_60).then(pl.col("bid_size")).otherwise(0).sum().over("market_id").alias("total_bid_30_60"),
            pl.when(cond_30_60).then(pl.col("ask_size")).otherwise(0).sum().over("market_id").alias("total_ask_30_60"),
        ])
        
        df = df.with_columns([
            (pl.col("total_bid_60") / (pl.col("total_ask_60") + 1e-9)).alias("depth_ratio_bid_ask"),
            ((pl.col("max_bid_60") + pl.col("max_ask_60")) / (pl.col("total_bid_60") + pl.col("total_ask_60") + 1e-9)).alias("depth_concentration"),
            ((pl.col("total_bid_30_60") / (pl.col("total_ask_30_60") + 1e-9)) - (pl.col("total_bid_30") / (pl.col("total_ask_30") + 1e-9))).alias("book_pressure_change")
        ])
        
        df = df.drop(["total_bid_60", "total_ask_60", "max_bid_60", "max_ask_60", "total_bid_30", "total_ask_30", "total_bid_30_60", "total_ask_30_60"])
    else:
        df = df.with_columns([
            pl.lit(None).cast(pl.Float64).alias("depth_ratio_bid_ask"),
            pl.lit(None).cast(pl.Float64).alias("depth_concentration"),
            pl.lit(None).cast(pl.Float64).alias("book_pressure_change"),
        ])
    return df
