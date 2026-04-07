"""Kelly criterion stake sizer with rolling calibration tracking.

Adjusts bet size based on:
1. Model's predicted edge (predicted prob vs market price)
2. Rolling calibration score (how well predictions match reality recently)
3. Fractional Kelly (conservative fraction to reduce variance)

Updates after each bet outcome.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np


@dataclass
class CalibrationWindow:
    """Tracks rolling calibration over recent predictions."""
    window_size: int = 200
    _predictions: deque = field(default_factory=lambda: deque(maxlen=200))
    _outcomes: deque = field(default_factory=lambda: deque(maxlen=200))

    def __post_init__(self) -> None:
        self._predictions = deque(maxlen=self.window_size)
        self._outcomes = deque(maxlen=self.window_size)

    def update(self, predicted_prob: float, actual_outcome: int) -> None:
        self._predictions.append(predicted_prob)
        self._outcomes.append(actual_outcome)

    @property
    def n_samples(self) -> int:
        return len(self._predictions)

    @property
    def calibration_ratio(self) -> float:
        """Ratio of actual win rate to mean predicted probability.

        1.0 = perfectly calibrated. >1 = model is underconfident. <1 = overconfident.
        Returns 1.0 if insufficient data.
        """
        if self.n_samples < 20:
            return 1.0
        mean_pred = np.mean(list(self._predictions))
        actual_rate = np.mean(list(self._outcomes))
        if mean_pred == 0:
            return 1.0
        return float(actual_rate / mean_pred)

    @property
    def rolling_accuracy(self) -> float:
        """Fraction of bets that were profitable in the window."""
        if self.n_samples == 0:
            return 0.5
        return float(np.mean(list(self._outcomes)))

    @property
    def brier_score(self) -> float:
        """Rolling Brier score (lower is better)."""
        if self.n_samples < 5:
            return 0.25  # prior
        preds = np.array(self._predictions)
        outs = np.array(self._outcomes)
        return float(np.mean((preds - outs) ** 2))


@dataclass
class KellySizer:
    """Fractional Kelly criterion stake sizer.

    Computes optimal stake based on predicted edge, adjusted by
    rolling calibration and a conservative Kelly fraction.
    """
    base_stake: float = 100.0
    max_stake: float = 500.0
    min_stake: float = 10.0
    kelly_fraction: float = 0.25  # quarter-Kelly for safety
    calibration_window: int = 200
    min_edge: float = 0.02  # minimum required edge to bet

    _calibration: CalibrationWindow = field(init=False)
    _total_bets: int = field(default=0, init=False)
    _total_pnl: float = field(default=0.0, init=False)

    def __post_init__(self) -> None:
        self._calibration = CalibrationWindow(window_size=self.calibration_window)

    def compute_kelly_stake(
        self,
        predicted_prob: float,
        market_price: float,
    ) -> float:
        """Compute Kelly-optimal stake for a bet.

        Args:
            predicted_prob: Model's predicted probability of winning.
            market_price: Price to enter (e.g., fav_prob from the market).

        Returns:
            Recommended stake amount. Returns 0 if edge is insufficient.
        """
        # Adjust prediction by rolling calibration
        cal_ratio = self._calibration.calibration_ratio
        adjusted_prob = np.clip(predicted_prob * cal_ratio, 0.01, 0.99)

        # Kelly formula for binary bet:
        # f* = (p * b - q) / b
        # where p = win prob, q = 1-p, b = net odds (payout ratio - 1)
        # For Polymarket: if you pay `market_price` and win $1, net odds = (1/market_price - 1)
        if market_price <= 0 or market_price >= 1:
            return 0.0

        b = (1.0 / market_price) - 1.0  # net odds
        p = adjusted_prob
        q = 1.0 - p

        kelly_f = (p * b - q) / b if b > 0 else 0.0

        # Check minimum edge
        edge = p - market_price
        if edge < self.min_edge or kelly_f <= 0:
            return 0.0

        # Apply fractional Kelly and scale to stake
        stake = self.base_stake * kelly_f * self.kelly_fraction / 0.05  # normalized to ~base_stake at 5% edge
        stake = np.clip(stake, self.min_stake, self.max_stake)

        return float(stake)

    def update(self, predicted_prob: float, outcome: int, pnl: float) -> None:
        """Update calibration after a bet resolves."""
        self._calibration.update(predicted_prob, outcome)
        self._total_bets += 1
        self._total_pnl += pnl

    def get_state(self) -> dict:
        return {
            "total_bets": self._total_bets,
            "total_pnl": self._total_pnl,
            "calibration_ratio": self._calibration.calibration_ratio,
            "rolling_accuracy": self._calibration.rolling_accuracy,
            "rolling_brier": self._calibration.brier_score,
            "calibration_samples": self._calibration.n_samples,
        }
