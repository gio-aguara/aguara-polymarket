"""Rolling retrain scheduler with recency-weighted samples.

Manages periodic retraining of the XGBoost model using an expanding
window with exponential decay weighting on older samples. Integrates
with drift detection to trigger early retrains.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import polars as pl
import xgboost as xgb


@dataclass
class RetrainScheduler:
    """Manages model retraining on a schedule or drift trigger.

    Keeps a buffer of resolved markets. Retrains when:
    - Buffer reaches `retrain_every` new samples, OR
    - External drift signal is received via `force_retrain()`
    """
    feature_cols: list[str]
    model_params: dict[str, Any]
    retrain_every: int = 500  # retrain after this many new outcomes
    decay_halflife_days: float = 14.0  # older samples weighted less
    min_train_samples: int = 1000

    _model: Any = field(default=None, init=False)
    _all_df: pl.DataFrame = field(default=None, init=False)
    _pending_rows: list[dict] = field(default_factory=list, init=False)
    _samples_since_retrain: int = field(default=0, init=False)
    _retrain_count: int = field(default=0, init=False)

    def initialize(self, historical_df: pl.DataFrame) -> None:
        """Bootstrap the model from historical data."""
        self._all_df = historical_df.clone()
        self._pending_rows = []
        self._retrain(reason="initial")

    def add_outcome(self, market_row: dict) -> bool:
        """Add a resolved market. Returns True if retrain was triggered.

        Pending rows are buffered as a Python list and only materialized into
        the DataFrame at retrain time. This avoids O(N²) concat costs when
        feeding many resolved markets between retrains.
        """
        self._pending_rows.append(market_row)
        self._samples_since_retrain += 1

        if self._samples_since_retrain >= self.retrain_every:
            self._retrain(reason=f"scheduled (every {self.retrain_every})")
            return True
        return False

    def _flush_pending(self) -> None:
        """Append buffered rows to the master DataFrame in a single concat."""
        if not self._pending_rows:
            return
        try:
            new_df = pl.DataFrame(self._pending_rows, schema=self._all_df.schema)
            self._all_df = pl.concat([self._all_df, new_df])
        except Exception:
            # Schema mismatch: try without explicit schema and let polars infer
            try:
                new_df = pl.DataFrame(self._pending_rows)
                # Align columns: keep only ones present in master
                cols = [c for c in self._all_df.columns if c in new_df.columns]
                self._all_df = pl.concat(
                    [self._all_df.select(cols), new_df.select(cols)],
                    how="vertical",
                )
            except Exception:
                pass  # give up on this batch
        self._pending_rows = []

    def force_retrain(self, reason: str = "drift detected") -> None:
        """Force a retrain (e.g., triggered by drift detector)."""
        self._retrain(reason=reason)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Get probability predictions from current model."""
        if self._model is None:
            raise RuntimeError("Model not initialized. Call initialize() first.")
        return self._model.predict_proba(X)[:, 1]

    @property
    def model(self) -> Any:
        return self._model

    def _retrain(self, reason: str) -> None:
        # Flush any buffered rows into the master DataFrame first
        self._flush_pending()

        if self._all_df is None or self._all_df.height < self.min_train_samples:
            return

        df = self._all_df
        available = [c for c in self.feature_cols if c in df.columns]

        X = df.select(available).fill_null(0.0).to_numpy().astype(np.float64)
        y = df.get_column("is_profitable").to_numpy().astype(np.float64)

        # Compute sample weights with exponential decay
        weights = self._compute_decay_weights(df)

        self._model = xgb.XGBClassifier(**self.model_params)
        self._model.fit(X, y, sample_weight=weights)

        self._samples_since_retrain = 0
        self._retrain_count += 1

        print(f"  [retrain #{self._retrain_count}] {reason} | "
              f"{df.height:,} samples, "
              f"effective weight span: {weights.min():.3f}-{weights.max():.3f}")

    def _compute_decay_weights(self, df: pl.DataFrame) -> np.ndarray:
        """Exponential decay weights: recent data weighted more heavily."""
        if "start_ts" not in df.columns:
            return np.ones(df.height)

        timestamps = df.get_column("start_ts").to_numpy().astype(np.float64)
        max_ts = timestamps.max()

        # Convert halflife from days to seconds
        halflife_secs = self.decay_halflife_days * 86400
        decay_rate = np.log(2) / halflife_secs

        age_secs = max_ts - timestamps
        weights = np.exp(-decay_rate * age_secs)

        # Normalize so mean weight = 1
        weights = weights / weights.mean()
        return weights

    def get_state(self) -> dict:
        return {
            "retrain_count": self._retrain_count,
            "total_samples": (self._all_df.height if self._all_df is not None else 0)
                             + len(self._pending_rows),
            "samples_since_retrain": self._samples_since_retrain,
            "pending_buffer": len(self._pending_rows),
        }
