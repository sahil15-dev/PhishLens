import hashlib
import json
from collections.abc import Iterator
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from ml.calibration import RiskThresholds, SigmoidCalibration
from ml.calibration_metrics import operating_point, reliability
from ml.features import FEATURE_VERSION, NUMERIC_FEATURES
from ml.inference import LinearURLModel, NumericTerm
from ml.metrics import evaluate
from ml.phase2_fit import bundle_payload


@pytest.fixture
def backend_settings(tmp_path: Path) -> Settings:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        model_path=tmp_path / "inference.json",
        baseline_metrics_path=tmp_path / "metrics.json",
        calibration_metrics_path=tmp_path / "calibration_metrics.json",
        email_model_path=tmp_path / "email-inference.json",
        email_metrics_path=tmp_path / "email-metrics.json",
        db_path=tmp_path / "history.sqlite3",
        hmac_key_path=tmp_path / "url-hmac.key",
        cors_origins=(),
        max_body_bytes=65_536,
        rate_limit_requests=60,
        rate_limit_seconds=60,
    )
    weights = {
        "uses_https": NumericTerm("uses_https", 0.5, 1, -4),
        "path_depth": NumericTerm("path_depth", 0, 1, 2),
    }
    model = LinearURLModel(
        -1,
        tuple(weights.get(key, NumericTerm(key, 0, 1, 0)) for key in NUMERIC_FEATURES),
        {},
        0,
    )
    calibrator = SigmoidCalibration(1.2, 0.2)
    thresholds = RiskThresholds(0.173, 0.853)
    artifact = bundle_payload(model, "sigmoid", calibrator, thresholds)
    settings.model_path.write_text(json.dumps(artifact), encoding="utf-8")
    model_digest = hashlib.sha256(settings.model_path.read_bytes()).hexdigest()

    labels = np.array([0, 0, 1, 1], dtype=np.uint8)
    raw = np.array([0.1, 0.6, 0.4, 0.9], dtype=np.float64)
    adjusted = np.array([0.07, 0.65, 0.35, 0.95], dtype=np.float64)
    curves = {
        "raw": asdict(reliability(labels, raw)),
        "sigmoid": asdict(reliability(labels, adjusted)),
    }
    date = "2026-01-15T00:00:00+00:00"
    base_report = {
        "schema_version": 1,
        "feature_version": FEATURE_VERSION,
        "model_name": "logistic_regression",
        "created_at_utc": date,
        "threshold": 0.5,
        "threshold_rule": "score > threshold",
        "confusion_matrix_labels": ["legitimate", "phishing"],
        "dataset": {"sha256": "a" * 64},
        "test": asdict(evaluate(labels, raw)),
    }
    phase2_report = {
        "schema_version": 1,
        "feature_version": FEATURE_VERSION,
        "created_at_utc": date,
        "model_version": f"phiusiil-logistic-{model_digest[:12]}",
        "calibration_method": "sigmoid",
        "inference_sha256": model_digest,
        "dataset_sha256": "a" * 64,
        "thresholds": asdict(thresholds),
        "method_selection": curves,
        "test": {
            "reliability": curves,
            "operating_points": {
                "likely_only": asdict(operating_point(labels, adjusted, thresholds.likely)),
                "suspicious_or_likely": asdict(
                    operating_point(labels, adjusted, thresholds.warning)
                ),
            },
        },
    }
    settings.baseline_metrics_path.write_text(json.dumps(base_report), encoding="utf-8")
    settings.calibration_metrics_path.write_text(json.dumps(phase2_report), encoding="utf-8")
    return settings


@pytest.fixture
def api_client(backend_settings: Settings) -> Iterator[TestClient]:
    with TestClient(
        create_app(backend_settings), base_url="http://localhost", client=("127.0.0.1", 50000)
    ) as client:
        yield client
