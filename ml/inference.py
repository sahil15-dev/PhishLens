"""Load a data-only Phase 2 artifact and explain URLs without network access."""

import hashlib
import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from ml.calibration import (
    Calibrator,
    IsotonicCalibration,
    RiskLevel,
    RiskThresholds,
    SigmoidCalibration,
)
from ml.explanations import EXPLANATION_VERSION, Contribution, Reason, strongest_reasons
from ml.features import FEATURE_VERSION, NUMERIC_FEATURES, InvalidURL, extract_features

ARTIFACT_SCHEMA = "phishlens-calibrated-logistic-v1"
DEFAULT_BUNDLE = Path("ml/artifacts/phase2/inference.json")
MAX_ARTIFACT_BYTES = 256 * 1024
_TLD = re.compile(r"[a-z0-9-]{1,63}|__none__")


class ModelArtifactError(ValueError):
    """The Phase 2 inference artifact could not be loaded."""


@dataclass(frozen=True, slots=True)
class NumericTerm:
    name: str
    mean: float
    scale: float
    coefficient: float


@dataclass(frozen=True, slots=True)
class LinearURLModel:
    intercept: float
    numeric: tuple[NumericTerm, ...]
    tld_weights: Mapping[str, float]
    fallback_tld_weight: float

    def contributions(self, features: Mapping[str, int | float | str]) -> tuple[Contribution, ...]:
        terms = []
        for term in self.numeric:
            value = float(features[term.name])
            log_odds = (value - term.mean) / term.scale * term.coefficient
            terms.append(Contribution(term.name, value, term.mean, log_odds))
        tld = str(features["tld"])
        terms.append(
            Contribution("tld", tld, None, self.tld_weights.get(tld, self.fallback_tld_weight))
        )
        return tuple(terms)


@dataclass(frozen=True, slots=True)
class Prediction:
    phishing_probability: float
    risk_score: float
    risk_level: RiskLevel
    model_version: str
    feature_version: str
    explanation_version: str
    baseline_log_odds: float
    model_log_odds: float
    contributions: tuple[Contribution, ...]
    risk_increasing: tuple[Reason, ...]
    risk_decreasing: tuple[Reason, ...]


@dataclass(frozen=True, slots=True)
class URLPredictor:
    model_version: str
    linear: LinearURLModel
    calibrator: Calibrator
    thresholds: RiskThresholds

    def predict(self, raw_url: str) -> Prediction:
        if not isinstance(raw_url, str):
            raise InvalidURL("URL input must be a string.")
        terms = self.linear.contributions(extract_features(raw_url))
        log_odds = math.fsum([self.linear.intercept, *(term.log_odds for term in terms)])
        probability = self.calibrator.probability(log_odds)
        increasing, decreasing = strongest_reasons(terms)
        return Prediction(
            phishing_probability=probability,
            risk_score=100 * probability,
            risk_level=self.thresholds.classify(probability),
            model_version=self.model_version,
            feature_version=FEATURE_VERSION,
            explanation_version=EXPLANATION_VERSION,
            baseline_log_odds=self.linear.intercept,
            model_log_odds=log_odds,
            contributions=terms,
            risk_increasing=increasing,
            risk_decreasing=decreasing,
        )


def _object(value: object, fields: set[str] | None = None) -> dict[str, object]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise ModelArtifactError("Expected a JSON object in the inference artifact.")
    if fields is not None and value.keys() != fields:
        raise ModelArtifactError("Unexpected fields in the inference artifact.")
    return dict(value)


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not -1e12 <= value <= 1e12:
        raise ModelArtifactError("Expected a finite, bounded number in the inference artifact.")
    return float(value)


def _array(value: object) -> list[object]:
    if not isinstance(value, list):
        raise ModelArtifactError("Expected a JSON array in the inference artifact.")
    return list(value)


def _parse_linear(value: object) -> LinearURLModel:
    params = _object(value, {"intercept", "numeric", "tld_weights", "fallback_tld_weight"})
    items = _array(params["numeric"])
    if len(items) != len(NUMERIC_FEATURES):
        raise ModelArtifactError("Unexpected numeric feature count in the inference artifact.")
    numeric = []
    for expected, item in zip(NUMERIC_FEATURES, items, strict=True):
        term = _object(item, {"name", "mean", "scale", "coefficient"})
        scale = _number(term["scale"])
        if term["name"] != expected or scale < 1e-12:
            raise ModelArtifactError("Incompatible numeric feature or scaling in the artifact.")
        numeric.append(
            NumericTerm(expected, _number(term["mean"]), scale, _number(term["coefficient"]))
        )
    tld_weights = _object(params["tld_weights"])
    if any(_TLD.fullmatch(tld) is None for tld in tld_weights):
        raise ModelArtifactError("Invalid suffix category in the inference artifact.")
    return LinearURLModel(
        _number(params["intercept"]),
        tuple(numeric),
        MappingProxyType({tld: _number(weight) for tld, weight in tld_weights.items()}),
        _number(params["fallback_tld_weight"]),
    )


def _parse_calibrator(value: object) -> Calibrator:
    params = _object(value)
    if params.get("method") == "sigmoid" and params.keys() == {"method", "slope", "intercept"}:
        return SigmoidCalibration(_number(params["slope"]), _number(params["intercept"]))
    if params.get("method") == "isotonic" and params.keys() == {"method", "knots", "probabilities"}:
        return IsotonicCalibration(
            tuple(_number(x) for x in _array(params["knots"])),
            tuple(_number(y) for y in _array(params["probabilities"])),
        )
    raise ModelArtifactError("Unsupported calibration method or parameters.")


def _unique_object(items: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(items)
    if len(items) != len(result):
        raise ModelArtifactError("Duplicate JSON fields in the inference artifact.")
    return result


def load_predictor(path: Path = DEFAULT_BUNDLE) -> URLPredictor:
    try:
        with path.open("rb") as file:
            raw = file.read(MAX_ARTIFACT_BYTES + 1)
    except FileNotFoundError:
        raise ModelArtifactError(
            "Inference artifact is missing. Run python -m ml.calibrate."
        ) from None
    except OSError:
        raise ModelArtifactError("Inference artifact could not be read.") from None
    if len(raw) > MAX_ARTIFACT_BYTES:
        raise ModelArtifactError("Inference artifact exceeds the size limit.")

    try:
        bundle = _object(
            json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object),
            {
                "schema",
                "feature_version",
                "explanation_version",
                "linear",
                "calibration",
                "thresholds",
            },
        )
        if bundle["schema"] != ARTIFACT_SCHEMA:
            raise ModelArtifactError("Unsupported inference artifact schema.")
        if bundle["feature_version"] != FEATURE_VERSION:
            raise ModelArtifactError("Model and URL feature versions differ.")
        if bundle["explanation_version"] != EXPLANATION_VERSION:
            raise ModelArtifactError("Model and explanation versions differ.")
        thresholds = _object(bundle["thresholds"], {"warning", "likely"})
        return URLPredictor(
            f"phiusiil-logistic-{hashlib.sha256(raw).hexdigest()[:12]}",
            _parse_linear(bundle["linear"]),
            _parse_calibrator(bundle["calibration"]),
            RiskThresholds(_number(thresholds["warning"]), _number(thresholds["likely"])),
        )
    except ModelArtifactError:
        raise
    except (ValueError, RecursionError):
        raise ModelArtifactError(
            "Malformed inference artifact or incompatible parameters."
        ) from None
