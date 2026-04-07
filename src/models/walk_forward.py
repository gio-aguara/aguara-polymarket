"""Walk-forward backtesting framework for Polymarket prediction models.

Implements expanding-window walk-forward validation per ADR-002:
no random splits, no lookahead bias. Splits are strictly temporal.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator, Protocol

import numpy as np
import polars as pl
from sklearn.metrics import brier_score_loss, roc_auc_score


# ── Types ────────────────────────────────────────────────────────────────────


class Classifier(Protocol):
    def fit(self, X: np.ndarray, y: np.ndarray) -> Any: ...
    def predict_proba(self, X: np.ndarray) -> np.ndarray: ...


@dataclass
class FoldResult:
    fold: int
    train_months: list[str]
    test_month: str
    train_size: int
    test_size: int
    auc: float
    brier: float
    ece: float
    predictions: np.ndarray
    actuals: np.ndarray


@dataclass
class WalkForwardResult:
    folds: list[FoldResult] = field(default_factory=list)

    @property
    def mean_auc(self) -> float:
        return float(np.mean([f.auc for f in self.folds]))

    @property
    def mean_brier(self) -> float:
        return float(np.mean([f.brier for f in self.folds]))

    @property
    def mean_ece(self) -> float:
        return float(np.mean([f.ece for f in self.folds]))

    def summary(self) -> dict[str, Any]:
        return {
            "n_folds": len(self.folds),
            "mean_auc": self.mean_auc,
            "mean_brier": self.mean_brier,
            "mean_ece": self.mean_ece,
            "per_fold": [
                {
                    "fold": f.fold,
                    "train_months": f.train_months,
                    "test_month": f.test_month,
                    "train_size": f.train_size,
                    "test_size": f.test_size,
                    "auc": f.auc,
                    "brier": f.brier,
                    "ece": f.ece,
                }
                for f in self.folds
            ],
        }


# ── Splitting ────────────────────────────────────────────────────────────────


def walk_forward_split(
    df: pl.DataFrame,
    train_months: list[str],
    test_month: str,
) -> Iterator[tuple[pl.DataFrame, pl.DataFrame]]:
    """Yield a single (train_df, test_df) split."""
    train_df = df.filter(pl.col("month").is_in(train_months))
    test_df = df.filter(pl.col("month") == test_month)
    yield train_df, test_df


def expanding_window_splits(
    df: pl.DataFrame,
    min_train_months: int = 1,
    month_col: str = "month",
) -> list[tuple[list[str], str]]:
    """Generate expanding-window splits from all available months.

    Each split uses all prior months for training, one month for testing.
    """
    months = sorted(df.get_column(month_col).unique().to_list())
    splits = []
    for i in range(min_train_months, len(months)):
        splits.append((months[:i], months[i]))
    return splits


# ── Feature preparation ─────────────────────────────────────────────────────


def compute_ece(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    """Expected Calibration Error."""
    bins = np.linspace(0, 1, n_bins + 1)
    ece = 0.0
    for i in range(n_bins):
        mask = (y_prob >= bins[i]) & (y_prob < bins[i + 1])
        if mask.sum() == 0:
            continue
        ece += mask.sum() / len(y_true) * abs(y_true[mask].mean() - y_prob[mask].mean())
    return float(ece)


def prepare_features(
    df: pl.DataFrame,
    feature_cols: list[str],
    target_col: str = "is_profitable",
) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Extract feature matrix and target from Polars DataFrame, filling nulls with median."""
    available = [c for c in feature_cols if c in df.columns]
    X_pl = df.select(available)

    X_pl = X_pl.with_columns([
        pl.when(pl.col(c).is_null())
        .then(pl.col(c).median())
        .otherwise(pl.col(c))
        .alias(c)
        for c in available
    ]).fill_null(0.0)

    X = X_pl.to_numpy().astype(np.float64)
    y = df.get_column(target_col).to_numpy().astype(np.float64)
    return X, y, available


# ── Full backtest ────────────────────────────────────────────────────────────


def walk_forward_backtest(
    df: pl.DataFrame,
    model_fn: type[Classifier] | Any,
    model_kwargs: dict[str, Any],
    feature_cols: list[str],
    target_col: str = "is_profitable",
    month_col: str = "month",
    min_train_months: int = 1,
) -> WalkForwardResult:
    """Run expanding-window walk-forward backtest.

    Trains a fresh model for each fold using all prior months,
    tests on the next month. No lookahead bias.
    """
    splits = expanding_window_splits(df, min_train_months, month_col)

    if not splits:
        raise ValueError(
            f"Not enough months for walk-forward. "
            f"Need at least {min_train_months + 1}."
        )

    result = WalkForwardResult()

    for fold_idx, (train_months, test_month) in enumerate(splits):
        train_df = df.filter(pl.col(month_col).is_in(train_months))
        test_df = df.filter(pl.col(month_col) == test_month)

        if train_df.height == 0 or test_df.height == 0:
            continue

        X_train, y_train, used_cols = prepare_features(train_df, feature_cols, target_col)
        X_test, y_test, _ = prepare_features(test_df, feature_cols, target_col)

        model = model_fn(**model_kwargs)
        model.fit(X_train, y_train)
        preds = model.predict_proba(X_test)[:, 1]

        auc = float(roc_auc_score(y_test, preds)) if len(np.unique(y_test)) > 1 else 0.5
        brier = float(brier_score_loss(y_test, preds))
        ece = compute_ece(y_test, preds)

        result.folds.append(FoldResult(
            fold=fold_idx,
            train_months=train_months,
            test_month=test_month,
            train_size=len(y_train),
            test_size=len(y_test),
            auc=auc,
            brier=brier,
            ece=ece,
            predictions=preds,
            actuals=y_test,
        ))

        print(
            f"  Fold {fold_idx}: train={','.join(train_months)} ({len(y_train):,}) "
            f"-> test={test_month} ({len(y_test):,}) | "
            f"AUC={auc:.4f} Brier={brier:.4f} ECE={ece:.4f}"
        )

    return result


def train_final_model(
    df: pl.DataFrame,
    model_fn: type[Classifier] | Any,
    model_kwargs: dict[str, Any],
    feature_cols: list[str],
    train_months: list[str],
    target_col: str = "is_profitable",
    month_col: str = "month",
) -> tuple[Any, list[str]]:
    """Train a final model on specified months. Returns (model, used_feature_cols)."""
    train_df = df.filter(pl.col(month_col).is_in(train_months))
    X_train, y_train, used_cols = prepare_features(train_df, feature_cols, target_col)
    model = model_fn(**model_kwargs)
    model.fit(X_train, y_train)
    return model, used_cols
