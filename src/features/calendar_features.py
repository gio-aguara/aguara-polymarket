import polars as pl

def add_calendar_features(df: pl.DataFrame) -> pl.DataFrame:
    """
    Add calendar and session features to the dataframe.
    Assumes `start_ts` is a column with Unix timestamps in seconds or milliseconds.
    If it's milliseconds, we divide by 1000.
    """
    # Assuming start_ts is in milliseconds based on earlier explore_features.py output (int64)
    # If it's seconds, datetime conversion handles it if we cast appropriately, 
    # but let's convert to datetime by assuming ms for consistency with JS/Polymarket
    
    # First, let's create a datetime column if not already there or use start_ts
    # In earlier explore, start_ts was Int64. Let's cast to datetime.
    # Polymarket uses microseconds in some places and seconds in others. 
    # Let's check the magnitude.
    # We will use pl.from_epoch
    
    # Check if start_ts is larger than 10^12 (ms)
    df = df.with_columns(
        pl.when(pl.col("start_ts") > 10**12).then(pl.col("start_ts") * 1000) # If ms, make it us
        .when(pl.col("start_ts") > 10**15).then(pl.col("start_ts")) # already us
        .otherwise(pl.col("start_ts") * 1_000_000).alias("_start_us") # if seconds, to us
    )
    
    df = df.with_columns(
        pl.from_epoch(pl.col("_start_us"), time_unit="us").alias("dt_utc")
    )
    
    df = df.with_columns([
        pl.col("dt_utc").dt.hour().alias("hour_of_day"),
        pl.col("dt_utc").dt.minute().alias("minute_of_day"),
        pl.col("dt_utc").dt.weekday().alias("day_of_week") # 1 = Monday, 7 = Sunday
    ])
    
    # minutes from start of day
    df = df.with_columns(
        (pl.col("hour_of_day") * 60 + pl.col("minute_of_day")).alias("minutes_from_midnight")
    )
    
    # is_us_session (14:30-21:00 UTC) -> 870 to 1260 mins
    # is_asia_session (00:00-08:00 UTC) -> 0 to 480 mins
    # is_eu_session (08:00-14:30 UTC) -> 480 to 870 mins
    df = df.with_columns([
        ((pl.col("minutes_from_midnight") >= 870) & (pl.col("minutes_from_midnight") < 1260)).cast(pl.Int32).alias("is_us_session"),
        ((pl.col("minutes_from_midnight") >= 0) & (pl.col("minutes_from_midnight") < 480)).cast(pl.Int32).alias("is_asia_session"),
        ((pl.col("minutes_from_midnight") >= 480) & (pl.col("minutes_from_midnight") < 870)).cast(pl.Int32).alias("is_eu_session"),
        (pl.col("day_of_week") >= 6).cast(pl.Int32).alias("is_weekend"),
        (1440 - pl.col("minutes_from_midnight")).alias("minutes_to_daily_close")
    ])
    
    return df.drop(["_start_us", "dt_utc", "minute_of_day", "minutes_from_midnight"])
