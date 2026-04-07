"""Feature engineering modules for Aguara.

Two paradigms coexist:
- DataFrame-level transforms (temporal, price_position, whale_signals): operate on
  combined DataFrames with .over("market_id") window functions. Idiomatic Polars.
- Stubbed interfaces (binance_micro): ready for live data integration.
"""

from src.features.temporal import build_temporal_features
from src.features.price_position import build_price_position_features
from src.features.whale_signals import extract_whale_signals
from src.features.binance_micro import fetch_binance_microstructure, compute_microstructure_features

__all__ = [
    "build_temporal_features",
    "build_price_position_features",
    "extract_whale_signals",
    "fetch_binance_microstructure",
    "compute_microstructure_features",
]
