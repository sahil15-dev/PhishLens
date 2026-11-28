"""Refit the committed baseline and export fitted calibration and preprocessing parameters."""

from collections.abc import Sequence
from dataclasses import asdict

import numpy as np
from pandas import DataFrame
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline

from ml.calibration import Calibrator, IsotonicCalibration, RiskThresholds, SigmoidCalibration
from ml.calibration_metrics import Labels, Probabilities
from ml.data import ClassCounts, Sample
from ml.explanations import EXPLANATION_VERSION
from ml.features import FEATURE_VERSION, NUMERIC_FEATURES
from ml.inference import ARTIFACT_SCHEMA, LinearURLModel, NumericTerm
from ml.split import Indices, Partition

VALIDATION_SEED = 1729
ROLES = ("calibration_fit", "method_selection", "threshold_tuning")


def validation_roles(
    samples: Sequence[Sample], labels: Labels, validation: Partition
) -> dict[str, Partition]:
    original = validation.indices
    groups = np.asarray([samples[position].group.key for position in original])
    splitter = StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=VALIDATION_SEED)
    folds: list[Indices] = [
        fold for _, fold in splitter.split(np.zeros(len(original)), labels[original], groups)
    ]
    roles: dict[str, Partition] = {}
    assigned: set[str] = set()
    for name, fold in zip(ROLES, (np.sort(np.concatenate(folds[:2])), *folds[2:]), strict=True):
        indices = original[fold]
        group_keys = frozenset(str(group) for group in groups[fold])
        positives = int(labels[indices].sum())
        if positives in {0, len(indices)}:
            raise ValueError(f"Phase 2 validation partition {name} is missing a class.")
        if assigned.intersection(group_keys):
            raise ValueError("A registered-domain group crosses Phase 2 validation partitions.")
        assigned.update(group_keys)
        roles[name] = Partition(
            indices, group_keys, ClassCounts(len(indices) - positives, positives)
        )
    if assigned != validation.groups:
        raise ValueError("Phase 2 partitions do not cover the original validation groups.")
    return roles


def export_linear(pipeline: Pipeline) -> LinearURLModel:
    if list(pipeline.classes_) != [0, 1]:
        raise ValueError("Expected binary logistic regression with phishing as the positive class.")
    preprocess = pipeline.named_steps["preprocess"]
    model = pipeline.named_steps["classifier"]
    if not isinstance(model, LogisticRegression):
        raise ValueError("Phase 2 explanations require a fitted logistic regression.")
    scaler = preprocess.named_transformers_["numeric"]
    encoder = preprocess.named_transformers_["tld"]
    coefficients = model.coef_[0]
    numeric = tuple(
        NumericTerm(name, float(mean), float(scale), float(coefficient))
        for name, mean, scale, coefficient in zip(
            NUMERIC_FEATURES,
            scaler.mean_,
            scaler.scale_,
            coefficients[: len(NUMERIC_FEATURES)],
            strict=True,
        )
    )
    known = [str(cat) for cat in encoder.categories_[0]]
    encoded = encoder.transform(DataFrame({"tld": [*known, "__unknown_suffix_probe__"]}))
    weights = encoded @ coefficients[len(NUMERIC_FEATURES) :]
    return LinearURLModel(
        float(model.intercept_[0]),
        numeric,
        {tld: float(weight) for tld, weight in zip(known, weights[:-1], strict=True)},
        float(weights[-1]),
    )


def fit_calibrators(log_odds: Probabilities, labels: Labels) -> dict[str, Calibrator]:
    sigmoid = LogisticRegression(penalty=None, max_iter=500).fit(log_odds.reshape(-1, 1), labels)
    isotonic = IsotonicRegression(out_of_bounds="clip", increasing=True).fit(log_odds, labels)
    return {
        "sigmoid": SigmoidCalibration(float(sigmoid.coef_[0, 0]), float(sigmoid.intercept_[0])),
        "isotonic": IsotonicCalibration(
            tuple(float(x) for x in isotonic.X_thresholds_),
            tuple(float(y) for y in isotonic.y_thresholds_),
        ),
    }


def map_probabilities(calibrator: Calibrator, log_odds: Probabilities) -> Probabilities:
    return np.fromiter(
        (calibrator.probability(float(value)) for value in log_odds),
        dtype=np.float64,
        count=len(log_odds),
    )


def bundle_payload(
    linear: LinearURLModel, method: str, calibrator: Calibrator, thresholds: RiskThresholds
) -> dict[str, object]:
    return {
        "schema": ARTIFACT_SCHEMA,
        "feature_version": FEATURE_VERSION,
        "explanation_version": EXPLANATION_VERSION,
        "linear": {
            "intercept": linear.intercept,
            "numeric": [asdict(term) for term in linear.numeric],
            "tld_weights": dict(linear.tld_weights),
            "fallback_tld_weight": linear.fallback_tld_weight,
        },
        "calibration": {"method": method, **asdict(calibrator)},
        "thresholds": asdict(thresholds),
    }
