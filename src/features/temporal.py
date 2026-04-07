import polars as pl

def build_temporal_features(df: pl.DataFrame, duration_minutes: int) -> pl.DataFrame:
    """
    Build temporal features for the trading session.
    """
    df = _calculate_time_features(df, duration_minutes)
    df = _assign_trading_phase(df, duration_minutes)
    return df

def _calculate_time_features(df: pl.DataFrame, duration_minutes: int) -> pl.DataFrame:
    if "start_date_us" in df.columns and "end_date_us" in df.columns:
        df = df.with_columns(
            ((pl.col("timestamp_us") - pl.col("start_date_us")) / 1e6).alias("t_seconds"),
            ((pl.col("end_date_us") - pl.col("timestamp_us")) / 1e6).alias("time_to_close")
        )
    else:
        df = df.with_columns(
            ((pl.col("timestamp_us") - pl.col("timestamp_us").min().over("market_id")) / 1e6).alias("t_seconds")
        )
        df = df.with_columns(
            ((duration_minutes * 60) - pl.col("t_seconds")).alias("time_to_close")
        )
    return df

def _assign_trading_phase(df: pl.DataFrame, duration_minutes: int) -> pl.DataFrame:
    if "time_to_close" in df.columns:
        df = df.with_columns(
            pl.when(pl.col("t_seconds") <= 60).then(pl.lit("entry"))
            .when(pl.col("time_to_close") <= 300).then(pl.lit("conviction"))
            .otherwise(pl.lit("middle")).alias("trading_phase")
        )
    else:
        df = df.with_columns(
            pl.when(pl.col("t_seconds") <= 60).then(pl.lit("entry"))
            .otherwise(pl.lit("middle")).alias("trading_phase")
        )
    return df
