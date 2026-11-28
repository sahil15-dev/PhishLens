"""Calculate binary classification metrics and chart measured evaluation results."""

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from sklearn.metrics import roc_auc_score

from ml.data import ClassCounts
from ml.model import DEFAULT_THRESHOLD, Scores


@dataclass(frozen=True, slots=True)
class Evaluation:
    precision: float
    recall: float
    f1: float
    roc_auc: float | None
    confusion_matrix: tuple[tuple[int, int], tuple[int, int]]
    class_counts: ClassCounts
    false_positives: int
    false_negatives: int


def evaluate(labels: NDArray[np.uint8], scores: Scores) -> Evaluation:
    predicted = scores > DEFAULT_THRESHOLD
    positive = labels == 1
    tp = int(np.count_nonzero(predicted & positive))
    fp = int(np.count_nonzero(predicted & ~positive))
    fn = int(np.count_nonzero(~predicted & positive))
    tn = int(np.count_nonzero(~predicted & ~positive))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0
    auc = float(roc_auc_score(labels, scores)) if tp + fn and tn + fp else None
    return Evaluation(
        precision, recall, f1, auc, ((tn, fp), (fn, tp)), ClassCounts(tn + fp, tp + fn), fp, fn
    )


def evaluation_chart(validation: Mapping[str, Evaluation], test: Evaluation) -> str:
    labels = {
        "logistic_regression": "Logistic regression",
        "hist_gradient_boosting": "Histogram gradient boosting",
    }
    bars = []
    for y, (name, result) in zip((140, 195), validation.items(), strict=True):
        bars.append(
            f'<text x="24" y="{y}" font-size="15">{labels[name]}</text>'
            f'<rect x="244" y="{y - 14}" width="180" height="18" rx="4" fill="#eee9fa"/>'
            f'<rect x="244" y="{y - 14}" width="{180 * result.f1:.2f}" height="18" '
            f'rx="4" fill="#785ad7"/>'
            f'<text x="438" y="{y}" font-size="15">{result.f1:.3f}</text>'
        )

    (tn, fp), (fn, tp) = test.confusion_matrix
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="950" height="280"
    viewBox="0 0 950 280" role="img" aria-labelledby="title">
  <title id="title">PhishLens validation F1 and held-out test confusion matrix</title>
  <rect width="950" height="280" fill="#fafaf7"/>
  <g font-family="system-ui,sans-serif" fill="#25213b">
    <text x="24" y="42" font-size="24" font-weight="bold">Validation F1</text>
    <text x="24" y="70" font-size="14">F1 for the phishing class on a scale from 0 to 1</text>
    {"".join(bars)}
    <text x="510" y="42" font-size="24" font-weight="bold">Held-out test</text>
    <text x="510" y="70" font-size="14">Rows show actual labels. Columns show predictions.</text>
    <text x="673" y="108" font-size="15">Legitimate</text>
    <text x="809" y="108" font-size="15">Phishing</text>
    <text x="510" y="148" font-size="15">Legitimate</text>
    <text x="510" y="204" font-size="15">Phishing</text>
    <rect x="654" y="119" width="118" height="48" rx="6" fill="#d7f3eb"/>
    <rect x="786" y="119" width="118" height="48" rx="6" fill="#fde4df"/>
    <rect x="654" y="175" width="118" height="48" rx="6" fill="#fde4df"/>
    <rect x="786" y="175" width="118" height="48" rx="6" fill="#d7f3eb"/>
    <g text-anchor="middle" font-size="20" font-weight="bold">
      <text x="713" y="151">{tn:,}</text><text x="845" y="151">{fp:,}</text>
      <text x="713" y="207">{fn:,}</text><text x="845" y="207">{tp:,}</text>
    </g>
  </g>
</svg>
"""
