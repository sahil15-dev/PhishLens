import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.schemas import HistoryEntry
from ml.calibration import RiskLevel, logistic
from ml.inference import load_predictor


def test_health_and_openapi(api_client: TestClient) -> None:
    response = api_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "version": "1.0.0",
        "model_ready": True,
        "email_model_ready": False,
        "history_ready": True,
        "metrics_ready": True,
        "model_version": response.json()["model_version"],
    }
    assert response.json()["model_version"].startswith("phiusiil-logistic-")
    schema = api_client.get("/openapi.json").json()
    assert set(schema["paths"]) == {
        "/health",
        "/analyze/url",
        "/analyze/email",
        "/history",
        "/model/metrics",
        "/model/metrics/email",
    }
    assert set(schema["paths"]["/history"]) == {"get", "delete"}
    assert "ErrorResponse" in schema["components"]["schemas"]


@pytest.mark.parametrize(
    ("url", "log_odds", "tier"),
    [
        ("https://example.com/", -3, "Low Risk"),
        ("https://example.com/verify", -1, "Suspicious"),
        ("http://example.org/verify", 3, "Likely Phishing"),
    ],
)
def test_analysis_uses_calibrated_output_and_real_explanations(
    api_client: TestClient,
    backend_settings: Settings,
    url: str,
    log_odds: float,
    tier: str,
) -> None:
    response = api_client.post("/analyze/url", json={"url": url})
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    output = response.json()
    assert UUID(output["scan_id"]).version == 4
    assert datetime.fromisoformat(output["timestamp"]).tzinfo == UTC
    assert output["risk_category"] == tier
    assert output["risk_score"] == pytest.approx(logistic(log_odds * 1.2 + 0.2) * 100)
    original = load_predictor(backend_settings.model_path).predict(url)
    reasons = sorted(
        (*original.risk_increasing, *original.risk_decreasing),
        key=lambda reason: (-abs(reason.log_odds), reason.feature),
    )
    assert output["explanations"] == [reason.text for reason in reasons]
    assert output["top_contributing_features"] == [
        {"feature": reason.feature, "direction": reason.direction, "log_odds": reason.log_odds}
        for reason in reasons
    ]
    assert output["model_version"] == original.model_version


def test_metrics_are_saved_held_out_measurements(
    api_client: TestClient,
    backend_settings: Settings,
) -> None:
    response = api_client.get("/model/metrics")
    assert response.status_code == 200
    actual = response.json()
    saved_base = json.loads(backend_settings.baseline_metrics_path.read_text(encoding="utf-8"))
    saved_calibration = json.loads(
        backend_settings.calibration_metrics_path.read_text(encoding="utf-8")
    )
    assert all(actual[key] == value for key, value in saved_base["test"].items())
    assert actual["calibration"]["held_out"] == saved_calibration["test"]["reliability"]
    assert actual["thresholds"] == saved_calibration["thresholds"]
    assert actual["model_version"] == saved_calibration["model_version"]
    assert actual["evaluation_metadata"]["evaluation_split"] == "held_out_test"
    assert actual["evaluation_metadata"]["test_rows"] == 4


@pytest.mark.parametrize("artifact", ["baseline_metrics_path", "calibration_metrics_path"])
def test_missing_metrics_are_explicit(backend_settings: Settings, artifact: str) -> None:
    getattr(backend_settings, artifact).unlink()
    with TestClient(
        create_app(backend_settings), base_url="http://localhost", client=("127.0.0.1", 50000)
    ) as client:
        health = client.get("/health").json()
        assert health["model_ready"] is True
        response = client.get("/model/metrics")
        if artifact == "baseline_metrics_path":
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "metrics_unavailable"
            assert health["metrics_ready"] is False
        else:
            assert response.status_code == 200
            assert response.json()["calibration"] is None
            assert response.json()["thresholds"] == {"warning": 0.173, "likely": 0.853}
        assert client.post("/analyze/url", json={"url": "https://example.com/"}).status_code == 200


def test_calibration_artifact_for_different_model_is_not_returned(
    backend_settings: Settings,
) -> None:
    report = backend_settings.calibration_metrics_path
    contents = json.loads(report.read_text(encoding="utf-8"))
    contents["model_version"] = "phiusiil-logistic-000000000000"
    contents["inference_sha256"] = "0" * 64
    report.write_text(json.dumps(contents), encoding="utf-8")
    with TestClient(
        create_app(backend_settings), base_url="http://localhost", client=("127.0.0.1", 50000)
    ) as client:
        result = client.get("/model/metrics").json()
        assert result["calibration"] is None
        assert result["model_version"] == load_predictor(backend_settings.model_path).model_version


@pytest.mark.parametrize("corrupt", [False, True])
def test_health_and_history_stay_available_without_a_predictor(
    backend_settings: Settings,
    corrupt: bool,
) -> None:
    if corrupt:
        backend_settings.model_path.write_text('{"incompatible": 42}', encoding="utf-8")
    else:
        backend_settings.model_path.unlink()
    with TestClient(
        create_app(backend_settings), base_url="http://localhost", client=("127.0.0.1", 50000)
    ) as client:
        response = client.get("/health")
        assert response.status_code == 200
        status = response.json()
        assert status["status"] == "degraded" and status["model_ready"] is False
        assert status["history_ready"] is True
        assert status["model_version"] is None
        analysis = client.post("/analyze/url", json={"url": "https://example.com/"})
        assert analysis.status_code == 503
        assert analysis.json()["error"]["code"] == "model_unavailable"
        assert client.get("/history").json()["total"] == 0


def test_database_and_fingerprints_persist_across_application_restarts(
    backend_settings: Settings,
) -> None:
    def start() -> TestClient:
        return TestClient(
            create_app(backend_settings), base_url="http://localhost", client=("127.0.0.1", 50000)
        )

    with start() as client:
        first = client.post("/analyze/url", json={"url": "https://example.com/"}).json()
        record = client.get("/history").json()["items"][0]
        assert record["scan_id"] == first["scan_id"]
        key = backend_settings.hmac_key_path.read_bytes()
    with start() as client:
        second = client.post("/analyze/url", json={"url": "HTTPS://EXAMPLE.COM:443"}).json()
        items = client.get("/history").json()["items"]
        assert [item["scan_id"] for item in items] == [second["scan_id"], first["scan_id"]]
        assert len({item["url_id"] for item in items}) == 1
        assert items[0]["url_id"] == record["url_id"]
        assert backend_settings.hmac_key_path.read_bytes() == key
        assert client.delete("/history").json() == {"deleted_count": 2}
        assert client.delete("/history").json() == {"deleted_count": 0}
    with start() as client:
        assert client.get("/history").json()["items"] == []
    with closing(sqlite3.connect(backend_settings.db_path)) as db:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "0001_scan_history",
        )


def test_history_pages_and_utc_calendar_filters(backend_settings: Settings) -> None:
    app = create_app(backend_settings)
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000)) as client:
        ids = []
        for day, risk in ((1, RiskLevel.LOW), (2, RiskLevel.SUSPICIOUS), (3, RiskLevel.SUSPICIOUS)):
            entry = HistoryEntry(
                scan_id=uuid4(),
                url_id=hashlib.sha256(str(day).encode()).hexdigest(),
                risk_score=4 if risk == RiskLevel.LOW else 19,
                risk_category=risk,
                model_version="fixture",
                timestamp=datetime(2026, 1, day, 23, 59, 59, 999999, UTC),
            )
            app.state.services.history.add(entry)
            ids.append(str(entry.scan_id))

        page = client.get("/history", params={"page": 2, "page_size": 1}).json()
        assert (page["page"], page["page_size"], page["total"]) == (2, 1, 3)
        assert [item["scan_id"] for item in page["items"]] == [ids[1]]
        filtered = client.get(
            "/history",
            params={
                "risk_category": "Suspicious",
                "start_date": "2026-01-01",
                "end_date": "2026-01-02",
            },
        ).json()
        assert filtered["total"] == 1
        assert [item["scan_id"] for item in filtered["items"]] == [ids[1]]
        assert client.get("/history", params={"page": 4, "page_size": 1}).json()["items"] == []

        for bad_query in (
            {"start_date": "2026-01-03", "end_date": "2026-01-01"},
            {"risk_category": "unknown"},
            {"page_size": "101"},
        ):
            response = client.get("/history", params=bad_query)
            assert response.status_code == 422
            assert response.json()["error"]["code"] == "invalid_request"
