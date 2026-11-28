"""Expose held-out results from the local Phase 1 and Phase 2 JSON reports."""

import logging
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel

from backend.config import Settings
from backend.schemas import (
    BinaryEvaluation,
    CalibrationEvaluation,
    CalibrationMethod,
    CalibrationSeries,
    Digest,
    EvaluationMetadata,
    MetricsResponse,
    OperatingPoint,
    Probability,
    ReliabilityEvaluation,
    RiskThresholds,
)
from ml.features import FEATURE_VERSION
from ml.inference import URLPredictor

logger = logging.getLogger(__name__)
_MAX_METRICS_BYTES = 1024 * 1024


class _Dataset(BaseModel):
    sha256: Digest


class _Phase1(BaseModel):
    schema_version: Literal[1]
    feature_version: str
    model_name: str
    created_at_utc: AwareDatetime
    threshold: Probability
    threshold_rule: Literal["score > threshold"]
    confusion_matrix_labels: tuple[Literal["legitimate"], Literal["phishing"]]
    dataset: _Dataset
    test: BinaryEvaluation


class _OperatingPoints(BaseModel):
    likely_only: OperatingPoint
    suspicious_or_likely: OperatingPoint


class _CalibrationTest(BaseModel):
    reliability: dict[CalibrationSeries, ReliabilityEvaluation]
    operating_points: _OperatingPoints


class _Phase2(BaseModel):
    schema_version: Literal[1]
    dataset_sha256: Digest
    inference_sha256: Digest
    feature_version: str
    model_version: str
    created_at_utc: AwareDatetime
    calibration_method: CalibrationMethod
    thresholds: RiskThresholds
    method_selection: dict[CalibrationSeries, ReliabilityEvaluation]
    test: _CalibrationTest


def _read(path: Path) -> bytes:
    with path.open("rb") as file:
        value = file.read(_MAX_METRICS_BYTES + 1)
    if len(value) > _MAX_METRICS_BYTES:
        raise ValueError("Metrics artifact exceeds its size limit.")
    return value


def _phase2_metrics(
    path: Path,
    base: _Phase1,
    predictor: URLPredictor | None,
) -> _Phase2 | None:
    try:
        report = _Phase2.model_validate_json(_read(path))
        if (
            report.dataset_sha256 != base.dataset.sha256
            or report.feature_version != base.feature_version
            or report.model_version != f"phiusiil-logistic-{report.inference_sha256[:12]}"
            or base.model_name != "logistic_regression"
            or set(report.test.reliability) != {"raw", report.calibration_method}
            or not {"raw", report.calibration_method} <= report.method_selection.keys()
        ):
            raise ValueError("Incompatible calibration metrics.")
        if predictor is not None and (
            report.model_version != predictor.model_version
            or report.thresholds.warning != predictor.thresholds.warning
            or report.thresholds.likely != predictor.thresholds.likely
        ):
            raise ValueError("Calibration metrics refer to a different predictor.")
    except (OSError, ValueError):
        logger.warning("Held-out calibration metrics are unavailable.")
        return None
    return report


def load_metrics(settings: Settings, predictor: URLPredictor | None) -> MetricsResponse | None:
    try:
        base = _Phase1.model_validate_json(_read(settings.baseline_metrics_path))
        (tn, fp), (fn, tp) = base.test.confusion_matrix
        if (
            base.feature_version != FEATURE_VERSION
            or tn + fp != base.test.class_counts.legitimate
            or fn + tp != base.test.class_counts.phishing
            or (fp, fn) != (base.test.false_positives, base.test.false_negatives)
        ):
            raise ValueError("Inconsistent baseline metrics.")
    except (OSError, ValueError):
        logger.warning("Held-out baseline metrics are unavailable.")
        return None

    phase2 = _phase2_metrics(settings.calibration_metrics_path, base, predictor)
    model_version = None
    thresholds = None
    calibration = None
    if predictor is not None:
        model_version = predictor.model_version
        thresholds = RiskThresholds(
            warning=predictor.thresholds.warning,
            likely=predictor.thresholds.likely,
        )
    if phase2 is not None:
        model_version = phase2.model_version
        thresholds = phase2.thresholds
        calibration = CalibrationEvaluation(
            method=phase2.calibration_method,
            evaluated_at=phase2.created_at_utc,
            method_selection=phase2.method_selection,
            held_out=phase2.test.reliability,
            operating_points={
                "likely_only": phase2.test.operating_points.likely_only,
                "suspicious_or_likely": phase2.test.operating_points.suspicious_or_likely,
            },
        )
    return MetricsResponse(
        **base.test.model_dump(),
        confusion_matrix_labels=base.confusion_matrix_labels,
        model_version=model_version,
        thresholds=thresholds,
        calibration=calibration,
        evaluation_metadata=EvaluationMetadata(
            evaluated_at=base.created_at_utc,
            dataset_sha256=base.dataset.sha256,
            classifier=base.model_name,
            feature_version=base.feature_version,
            baseline_score_threshold=base.threshold,
            baseline_threshold_rule=base.threshold_rule,
            test_rows=tn + fp + fn + tp,
        ),
    )
