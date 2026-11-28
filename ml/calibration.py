"""Small, offline probability mappings and risk categories."""

import math
from bisect import bisect_right
from dataclasses import dataclass
from enum import StrEnum


def logistic(value: float) -> float:
    if value >= 0:
        return 1.0 / (1.0 + math.exp(-value))
    exp_value = math.exp(value)
    return exp_value / (1.0 + exp_value)


@dataclass(frozen=True, slots=True)
class SigmoidCalibration:
    slope: float
    intercept: float

    def __post_init__(self) -> None:
        if not math.isfinite(self.slope) or self.slope <= 0 or not math.isfinite(self.intercept):
            raise ValueError("The sigmoid calibration must be finite and increasing.")

    def probability(self, log_odds: float) -> float:
        return logistic(self.slope * log_odds + self.intercept)


@dataclass(frozen=True, slots=True)
class IsotonicCalibration:
    knots: tuple[float, ...]
    probabilities: tuple[float, ...]

    def __post_init__(self) -> None:
        if (
            not self.knots
            or len(self.knots) != len(self.probabilities)
            or any(not math.isfinite(x) for x in self.knots)
            or any(a >= b for a, b in zip(self.knots, self.knots[1:], strict=False))
            or any(not 0 <= y <= 1 for y in self.probabilities)
            or any(a > b for a, b in zip(self.probabilities, self.probabilities[1:], strict=False))
        ):
            raise ValueError("The isotonic calibration must have ordered finite knots and levels.")

    def probability(self, log_odds: float) -> float:
        index = bisect_right(self.knots, log_odds)
        if index == 0:
            return self.probabilities[0]
        if index == len(self.knots):
            return self.probabilities[-1]
        x0, x1 = self.knots[index - 1], self.knots[index]
        y0, y1 = self.probabilities[index - 1], self.probabilities[index]
        return y0 + (y1 - y0) * (log_odds - x0) / (x1 - x0)


type Calibrator = SigmoidCalibration | IsotonicCalibration


class RiskLevel(StrEnum):
    LOW = "Low Risk"
    SUSPICIOUS = "Suspicious"
    LIKELY = "Likely Phishing"


@dataclass(frozen=True, slots=True)
class RiskThresholds:
    warning: float
    likely: float

    def __post_init__(self) -> None:
        if not 0 <= self.warning < self.likely <= 1:
            raise ValueError("Risk thresholds must be ordered and between 0 and 1.")

    def classify(self, probability: float) -> RiskLevel:
        if not 0 <= probability <= 1:
            raise ValueError("Phishing probability must be between 0 and 1.")
        if probability >= self.likely:
            return RiskLevel.LIKELY
        if probability >= self.warning:
            return RiskLevel.SUSPICIOUS
        return RiskLevel.LOW
