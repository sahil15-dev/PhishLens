import json
import math
import socket
from pathlib import Path
from typing import Any, cast

import joblib
import numpy as np
import pytest

from ml.calibration import RiskThresholds, SigmoidCalibration, logistic
from ml.features import NUMERIC_FEATURES, InvalidURL, extract_features, parse_url
from ml.inference import (
    MAX_ARTIFACT_BYTES,
    LinearURLModel,
    ModelArtifactError,
    NumericTerm,
    load_predictor,
)
from ml.model import candidates, feature_frame, phishing_scores
from ml.phase2_fit import bundle_payload, export_linear


@pytest.fixture
def payload() -> dict[str, object]:
    weights = {
        "url_length": NumericTerm("url_length", 24, 4, 0.6),
        "uses_https": NumericTerm("uses_https", 0.25, 0.5, -1.3),
        "is_ip": NumericTerm("is_ip", 0.1, 1, 1.5),
        "has_punycode": NumericTerm("has_punycode", 0, 1, 0.7),
        "keyword_verify": NumericTerm("keyword_verify", 0.2, 1, 0.3),
    }
    linear = LinearURLModel(
        -1,
        tuple(weights.get(name, NumericTerm(name, 0, 1, 0)) for name in NUMERIC_FEATURES),
        {"com": -0.6, "__none__": 0.2},
        0.3,
    )
    return bundle_payload(linear, "sigmoid", SigmoidCalibration(1.1, 0.2), RiskThresholds(0.1, 0.7))


@pytest.fixture
def bundle(tmp_path: Path, payload: dict[str, object]) -> Path:
    path = tmp_path / "inference.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_exact_contributions_and_faithful_reasons(bundle: Path) -> None:
    url = "http://192.0.2.4/verify"
    features = extract_features(url)
    result = load_predictor(bundle).predict(url)
    terms = {term.feature: term.log_odds for term in result.contributions}
    assert terms["is_ip"] == pytest.approx(1.5 * (1 - 0.1))
    assert terms["uses_https"] == pytest.approx(-1.3 * (0 - 0.25) / 0.5)
    assert terms["keyword_verify"] == pytest.approx(0.3 * (1 - 0.2))
    assert terms["url_length"] == pytest.approx(0.6 * (float(features["url_length"]) - 24) / 4)
    assert terms["tld"] == 0.2
    assert result.model_log_odds == pytest.approx(result.baseline_log_odds + sum(terms.values()))
    assert result.phishing_probability == pytest.approx(logistic(1.1 * result.model_log_odds + 0.2))
    assert result.risk_score == pytest.approx(result.phishing_probability * 100)
    assert result.risk_increasing[0].feature == "is_ip"
    assert "literal IP address" in result.risk_increasing[0].text
    assert all(reason.log_odds > 0 for reason in result.risk_increasing)
    assert all(reason.log_odds < 0 for reason in result.risk_decreasing)
    assert len(result.risk_increasing) <= 3
    assert len(result.risk_decreasing) <= 3
    assert math.isfinite(result.model_log_odds)


def test_negative_and_present_evidence(bundle: Path) -> None:
    predictor = load_predictor(bundle)
    named = predictor.predict("https://example.com/")
    reasons = {reason.feature: reason for reason in named.risk_decreasing}
    assert "The URL uses HTTPS." in reasons["uses_https"].text
    assert ".com." in reasons["tld"].text
    idn = predictor.predict("https://xn--bcher-kva.example/")
    positive = {reason.feature: reason for reason in idn.risk_increasing}
    assert "uses Punycode" in positive["has_punycode"].text
    assert "homograph" not in positive["has_punycode"].text


def test_inference_is_deterministic_offline_and_keeps_input_private(
    bundle: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("URL inference must neither open a connection nor deserialize Python objects.")

    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(joblib, "load", forbidden)
    predictor = load_predictor(bundle)
    url = "https://example.com/path?token=secret-fixture-value"
    result = predictor.predict(url)
    assert result == predictor.predict("HTTPS://EXAMPLE.COM:443/path?token=secret-fixture-value")
    assert result == load_predictor(bundle).predict(url)
    assert 0 <= result.phishing_probability <= 1
    assert "secret-fixture-value" not in repr(result)


@pytest.mark.parametrize(
    "url",
    [
        "",
        "file:///sensitive-fixture",
        "http://example.com/%ZZ",
        "https://example.com/" + "x" * 8192,
        "http://0177.0.0.1/",
    ],
)
def test_invalid_urls_fail_with_no_input_in_errors(bundle: Path, url: str) -> None:
    with pytest.raises(InvalidURL) as error:
        load_predictor(bundle).predict(url)
    assert not url or url not in str(error.value)


def test_non_string_is_rejected(bundle: Path) -> None:
    with pytest.raises(InvalidURL, match="must be a string"):
        load_predictor(bundle).predict(cast(str, None))


@pytest.mark.parametrize(
    ("field", "match"),
    [
        ("schema", "schema"),
        ("feature_version", "feature versions"),
        ("explanation_version", "explanation versions"),
        ("calibration", "calibration method"),
    ],
)
def test_incompatible_artifacts(
    tmp_path: Path, payload: dict[str, object], field: str, match: str
) -> None:
    payload[field] = "unsupported"
    path = tmp_path / "incompatible.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    # Calibration expects a JSON object before choosing which parameters to read.
    if field == "calibration":
        payload[field] = {"method": "unsupported"}
        path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ModelArtifactError, match=match):
        load_predictor(path)


@pytest.mark.parametrize(
    "raw",
    [
        b"\x80\x04K\x01.",
        b'{"schema": 1, "schema": 2}',
        b"\xff",
        b"x" * (MAX_ARTIFACT_BYTES + 1),
    ],
    ids=["pickle", "duplicate-fields", "invalid-utf8", "oversized"],
)
def test_invalid_serialization_is_rejected(tmp_path: Path, raw: bytes) -> None:
    path = tmp_path / "untrusted"
    path.write_bytes(raw)
    with pytest.raises(ModelArtifactError):
        load_predictor(path)


def test_invalid_model_parameters(tmp_path: Path, payload: dict[str, Any]) -> None:
    path = tmp_path / "invalid.json"
    payload["linear"]["numeric"][0]["scale"] = 0
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ModelArtifactError, match="scaling"):
        load_predictor(path)


def test_missing_bundle_has_actionable_error(tmp_path: Path) -> None:
    with pytest.raises(ModelArtifactError, match=r"python -m ml\.calibrate"):
        load_predictor(tmp_path / "missing.json")


def test_export_matches_fitted_preprocessing_and_fallback(tmp_path: Path) -> None:
    training = [
        parse_url(f"https://example.com/{i}" if i < 23 else f"http://example.com/verify?q={i}")
        for i in range(45)
    ]
    training.append(parse_url("https://example.org/"))
    labels = np.array([0] * 23 + [1] * 22 + [0], dtype=np.uint8)
    pipeline = candidates(967)["logistic_regression"].fit(feature_frame(training), labels)
    linear = export_linear(pipeline)
    path = tmp_path / "fitted.json"
    payload = bundle_payload(linear, "sigmoid", SigmoidCalibration(1, 0), RiskThresholds(0.1, 0.8))
    path.write_text(json.dumps(payload), encoding="utf-8")
    predictor = load_predictor(path)
    inputs = (
        "https://example.com/",
        "https://example.org/path?request=x",
        "http://example.net/verify?ref=123",
    )
    frame = feature_frame(parse_url(url) for url in inputs)
    logits = pipeline.decision_function(frame)
    probabilities = phishing_scores(pipeline, frame)
    assert linear.tld_weights["org"] == linear.fallback_tld_weight
    for url, log_odds, probability in zip(inputs, logits, probabilities, strict=True):
        predicted = predictor.predict(url)
        assert predicted.model_log_odds == pytest.approx(log_odds, abs=1e-10)
        assert predicted.phishing_probability == pytest.approx(probability, abs=1e-10)
