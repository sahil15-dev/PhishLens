"""Evaluate probability reliability and choose fixed risk thresholds."""

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from ml.calibration import RiskThresholds

WARNING_RECALL_TARGET = 0.97
WARNING_FPR_BUDGET = 0.10
LIKELY_PRECISION_TARGET = 0.98
THRESHOLD_STEPS = 1000
BIN_COUNT = 10

type Labels = NDArray[np.uint8]
type Probabilities = NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class OperatingPoint:
    true_negatives: int
    false_positives: int
    false_negatives: int
    true_positives: int
    precision: float
    recall: float
    false_positive_rate: float


def _operating_point(positives: int, negatives: int, tp: int, fp: int) -> OperatingPoint:
    return OperatingPoint(
        negatives - fp,
        fp,
        positives - tp,
        tp,
        tp / (tp + fp) if tp + fp else 0.0,
        tp / positives,
        fp / negatives,
    )


def _class_counts(labels: Labels) -> tuple[int, int]:
    positives = int(np.count_nonzero(labels == 1))
    negatives = int(np.count_nonzero(labels == 0))
    if len(labels) != positives + negatives or not positives or not negatives:
        raise ValueError("Threshold evaluation requires both binary classes.")
    return positives, negatives


def operating_point(
    labels: Labels, scores: Probabilities, threshold: float, *, inclusive: bool = True
) -> OperatingPoint:
    positives, negatives = _class_counts(labels)
    warned = scores >= threshold if inclusive else scores > threshold
    return _operating_point(
        positives,
        negatives,
        int(np.count_nonzero(warned & (labels == 1))),
        int(np.count_nonzero(warned & (labels == 0))),
    )


def select_thresholds(labels: Labels, scores: Probabilities) -> RiskThresholds:
    positives, negatives = _class_counts(labels)
    order = np.argsort(scores)
    ordered = scores[order]
    prefix = np.concatenate(([0], np.cumsum(labels[order], dtype=np.int64)))
    grid = np.arange(THRESHOLD_STEPS + 1, dtype=np.float64) / THRESHOLD_STEPS
    starts = np.searchsorted(ordered, grid, side="left")
    tps = positives - prefix[starts]
    fps = len(labels) - starts - tps

    warning_options = [
        index for index in range(THRESHOLD_STEPS) if tps[index] / positives >= WARNING_RECALL_TARGET
    ]
    within_budget = [
        index for index in warning_options if fps[index] / negatives <= WARNING_FPR_BUDGET
    ]
    warning = min(within_budget or warning_options, key=lambda index: (fps[index], -index))
    likely_options = [
        index
        for index in range(warning + 1, len(grid))
        if tps[index] + fps[index]
        and tps[index] / (tps[index] + fps[index]) >= LIKELY_PRECISION_TARGET
    ]
    if not likely_options:
        raise ValueError(
            "No threshold above the warning cutoff met the Likely Phishing precision target."
        )
    likely = max(likely_options, key=lambda index: (tps[index], -fps[index], index))
    return RiskThresholds(float(grid[warning]), float(grid[likely]))


@dataclass(frozen=True, slots=True)
class ReliabilityBin:
    lower: float
    upper: float
    count: int
    mean_probability: float | None
    observed_fraction: float | None


@dataclass(frozen=True, slots=True)
class Reliability:
    brier: float
    bins: tuple[ReliabilityBin, ...]


def reliability(labels: Labels, probabilities: Probabilities) -> Reliability:
    if (
        labels.ndim != 1
        or labels.shape != probabilities.shape
        or not len(labels)
        or not np.all((labels == 0) | (labels == 1))
        or not np.all(np.isfinite(probabilities) & (probabilities >= 0) & (probabilities <= 1))
    ):
        raise ValueError("Reliability requires aligned binary labels and probabilities in [0, 1].")
    indices = np.minimum((probabilities * BIN_COUNT).astype(int), BIN_COUNT - 1)
    bins = []
    for index in range(BIN_COUNT):
        members = indices == index
        count = int(np.count_nonzero(members))
        bins.append(
            ReliabilityBin(
                index / BIN_COUNT,
                (index + 1) / BIN_COUNT,
                count,
                float(probabilities[members].mean()) if count else None,
                float(labels[members].mean()) if count else None,
            )
        )
    return Reliability(float(np.mean(np.square(probabilities - labels))), tuple(bins))


_COLORS = {"raw": "#536178", "sigmoid": "#6242b8", "isotonic": "#9c3f77"}
_NAMES = {"raw": "Uncalibrated", "sigmoid": "Sigmoid", "isotonic": "Isotonic"}


def _panel(x: int, title: str, series: dict[str, Reliability]) -> str:
    y, side = 380, 280
    chart = [
        f'<text x="{x}" y="45" font-size="23" font-weight="bold">{title}</text>',
        f'<rect x="{x}" y="{y - side}" width="{side}" height="{side}" '
        'fill="#fff" stroke="#beb8cc"/>',
        f'<path d="M{x},{y} L{x + side},{y - side}" stroke="#878292" stroke-dasharray="5 5"/>',
        f'<text x="{x}" y="425" font-size="14">Mean predicted phishing probability</text>',
        f'<text transform="translate({x - 53} 380) rotate(-90)" font-size="14">'
        "Observed phishing fraction</text>",
    ]
    for tick in range(6):
        position = tick * side / 5
        label = f"{tick / 5:.1f}"
        chart.append(f'<text x="{x + position}" y="401" text-anchor="middle">{label}</text>')
        chart.append(f'<text x="{x - 9}" y="{y - position + 4}" text-anchor="end">{label}</text>')
    for index, (name, result) in enumerate(series.items()):
        color = _COLORS[name]
        points = [
            (
                x + b.mean_probability * side,
                y - b.observed_fraction * side,
                2 + min(4, math.log10(b.count)),
            )
            for b in result.bins
            if b.mean_probability is not None and b.observed_fraction is not None
        ]
        positions = " ".join(f"{cx:.2f},{cy:.2f}" for cx, cy, _ in points)
        chart.append(
            f'<polyline points="{positions}" fill="none" stroke="{color}" stroke-width="2"/>'
        )
        for cx, cy, radius in points:
            chart.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{radius:.2f}" fill="{color}"/>')
        chart.append(
            f'<text x="{x}" y="{454 + index * 19}" fill="{color}">'
            f"{_NAMES[name]} · Brier {result.brier:.5f}</text>"
        )
    return "\n".join(chart)


def reliability_chart(selection: dict[str, Reliability], final: dict[str, Reliability]) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 830 525" role="img"
    aria-labelledby="title description">
  <title id="title">PhishLens probability reliability</title>
  <desc id="description">Validation method comparison and locked held-out test. The dashed
    diagonal shows perfect calibration. Larger points represent more URLs.</desc>
  <rect width="830" height="525" fill="#fafaf7"/>
  <g font-family="system-ui,sans-serif" fill="#25213b" font-size="13">
    {_panel(80, "Validation method selection", selection)}
    {_panel(495, "Held-out test", final)}
  </g>
</svg>
"""
