import hashlib
import hmac
import logging
import socket
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from backend.config import Settings
from backend.history import load_hmac_key
from backend.main import create_app
from backend.middleware import RateLimiter
from backend.service import Services
from ml.features import MAX_URL_LENGTH, parse_url


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({"url": "ftp://example.com/private-fixture"}, "invalid_url"),
        ({"url": " https://example.org/"}, "invalid_url"),
        ({"url": "http://exam_ple.com/"}, "invalid_url"),
        ({"url": "http://example.com/illegal%ZZ"}, "invalid_url"),
        ({"url": "https://example.com/" + "a" * MAX_URL_LENGTH}, "invalid_request"),
        ({"url": 42}, "invalid_request"),
        ({"url": "https://example.net/", "secret": "private-fixture"}, "invalid_request"),
        ({}, "invalid_request"),
    ],
    ids=["scheme", "whitespace", "host", "escape", "url-length", "type", "extra", "missing"],
)
def test_redacted_input_errors(
    api_client: TestClient,
    payload: dict[str, object],
    code: str,
) -> None:
    response = api_client.post("/analyze/url", json=payload)
    assert response.status_code == 422
    assert set(response.json()) == {"error"}
    assert response.json()["error"]["code"] == code
    assert "private-fixture" not in response.text
    assert api_client.get("/history").json()["total"] == 0


def test_malformed_json_and_unexpected_media_types(api_client: TestClient) -> None:
    invalid = api_client.post(
        "/analyze/url",
        content=b'{"url":"https://example.net/?token=private-fixture"',
        headers={"Content-Type": "application/json"},
    )
    assert invalid.status_code == 422
    assert "private-fixture" not in invalid.text
    for headers in (
        {"Content-Type": "text/plain"},
        {"Content-Type": "application/json", "Content-Encoding": "gzip"},
    ):
        response = api_client.post("/analyze/url", content=b"{}", headers=headers)
        assert response.status_code == 415
        assert response.json()["error"]["code"] == "unsupported_media_type"


def test_request_size_limit_reads_streamed_bytes(backend_settings: Settings) -> None:
    backend_settings.max_body_bytes = 256
    with TestClient(
        create_app(backend_settings), base_url="http://localhost", client=("127.0.0.1", 50000)
    ) as client:
        headers = {"Content-Type": "application/json"}
        body = b'{"url":"https://example.com/' + b"a" * 250 + b'"}'
        declared = client.post("/analyze/url", content=body, headers=headers)
        streamed = client.post(
            "/analyze/url",
            content=iter([body[:150], body[150:]]),
            headers=headers,
        )
        assert "Content-Length" in declared.request.headers
        assert "Content-Length" not in streamed.request.headers
        for rejected in (declared, streamed):
            assert rejected.status_code == 413
            assert rejected.json()["error"]["code"] == "body_too_large"
        small = client.post("/analyze/url", json={"url": "https://example.com/"})
        assert small.status_code == 200
        assert client.get("/history").json()["total"] == 1


def test_rate_limit_preserves_health_and_sets_retry_after(backend_settings: Settings) -> None:
    backend_settings.rate_limit_requests = 1
    with TestClient(
        create_app(backend_settings), base_url="http://localhost", client=("127.0.0.1", 50000)
    ) as client:
        assert client.get("/history").status_code == 200
        denied = client.get("/history")
        assert denied.status_code == 429
        assert denied.json()["error"]["code"] == "rate_limited"
        assert 1 <= int(denied.headers["Retry-After"]) <= 60
        assert client.get("/health").status_code == 200


def test_rate_limit_window_recovers_at_the_boundary() -> None:
    now = 10.0

    def clock() -> float:
        return now

    limiter = RateLimiter(2, 5, clock)
    assert limiter.retry_after() is None
    assert limiter.retry_after() is None
    now = 13.3
    assert limiter.retry_after() == 2
    now = 15.0
    assert limiter.retry_after() is None


def test_default_origin_policy_and_host_guard(api_client: TestClient) -> None:
    for headers, code in (
        ({"Host": "example.org"}, "local_only"),
        ({"Host": "localhost.example.org"}, "local_only"),
        ({"Origin": "http://localhost:5173"}, "origin_not_allowed"),
        ({"Origin": "https://example.org"}, "origin_not_allowed"),
        ({"Origin": "null"}, "origin_not_allowed"),
        ({"Origin": "chrome-extension://" + "a" * 32}, "origin_not_allowed"),
    ):
        response = api_client.delete("/history", headers=headers)
        assert response.status_code == 403
        assert response.json()["error"]["code"] == code
        assert "Access-Control-Allow-Origin" not in response.headers
    assert api_client.get("/history", headers={"Origin": "http://localhost"}).status_code == 200


def test_nonloopback_peer_cannot_read_or_clear_history(backend_settings: Settings) -> None:
    with TestClient(
        create_app(backend_settings), base_url="http://127.0.0.1", client=("192.0.2.15", 50000)
    ) as client:
        for response in (client.get("/history"), client.delete("/history")):
            assert response.status_code == 403
            assert response.json()["error"]["code"] == "local_only"


def test_cors_allows_only_explicit_browser_origins(backend_settings: Settings) -> None:
    origin = "http://127.0.0.1:5173"
    backend_settings.cors_origins = (origin,)
    with TestClient(
        create_app(backend_settings), base_url="http://localhost", client=("127.0.0.1", 50000)
    ) as client:
        preflight = client.options(
            "/analyze/url",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers["Access-Control-Allow-Origin"] == origin
        allowed = client.post(
            "/analyze/url", json={"url": "https://example.com/"}, headers={"Origin": origin}
        )
        assert allowed.status_code == 200
        assert allowed.headers["Access-Control-Allow-Origin"] == origin
        disallowed = client.options(
            "/history",
            headers={"Origin": "https://example.org", "Access-Control-Request-Method": "DELETE"},
        )
        assert disallowed.status_code == 403
        bad_method = client.options(
            "/history", headers={"Origin": origin, "Access-Control-Request-Method": "PUT"}
        )
        assert bad_method.status_code == 400
        assert bad_method.json()["error"]["code"] == "cors_preflight_rejected"


def test_extension_origin_only_allows_url_analysis(backend_settings: Settings) -> None:
    origin = "chrome-extension://" + "a" * 32
    settings = backend_settings.model_copy(update={"extension_origin": origin})
    with TestClient(
        create_app(settings), base_url="http://localhost", client=("127.0.0.1", 50000)
    ) as client:
        headers = {"Origin": origin}
        preflight = client.options(
            "/analyze/url",
            headers={
                **headers,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers["Access-Control-Allow-Origin"] == origin
        allowed = client.post(
            "/analyze/url", headers=headers, json={"url": "https://example.test/"}
        )
        assert allowed.status_code == 200
        assert allowed.headers["Access-Control-Allow-Origin"] == origin
        denied = (
            client.get("/history", headers=headers),
            client.delete("/history", headers=headers),
            client.post("/analyze/email", headers=headers, json={"body": "Review this message."}),
            client.options(
                "/analyze/url",
                headers={**headers, "Access-Control-Request-Method": "DELETE"},
            ),
            client.post(
                "/analyze/url",
                headers={"Origin": "chrome-extension://" + "b" * 32},
                json={"url": "https://example.test/"},
            ),
        )
        for response in denied:
            assert response.status_code == 403
            assert response.json()["error"]["code"] == "origin_not_allowed"
            assert "Access-Control-Allow-Origin" not in response.headers


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "chrome-extension://*",
        "chrome-extension://" + "a" * 31,
        "chrome-extension://" + "q" * 32,
        "chrome-extension://" + "a" * 32 + "/",
        "chrome-extension://" + "a" * 32 + ":8000",
        "chrome-extension://" + "a" * 32 + "?x=1",
        "https://" + "a" * 32,
    ],
)
def test_extension_settings_require_exact_chrome_origin(origin: str) -> None:
    with pytest.raises(ValueError, match="32-character Chrome ID"):
        Settings(_env_file=None, extension_origin=origin)  # type: ignore[call-arg]


@pytest.mark.parametrize("origin", ["*", "https://example.org", "http://localhost:5173/"])
def test_cors_settings_reject_wildcards_public_origins_and_paths(origin: str) -> None:
    with pytest.raises(ValueError, match="exact HTTP"):
        Settings(_env_file=None, cors_origins=(origin,))  # type: ignore[call-arg]


def test_errors_never_expose_unhandled_failure_details(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail(service: Services, url: str) -> None:
        raise RuntimeError("private-fixture at " + url)

    monkeypatch.setattr(Services, "analyze", fail)
    with caplog.at_level(logging.DEBUG):
        failed = api_client.post(
            "/analyze/url", json={"url": "https://example.org/private-fixture"}
        )
    assert failed.status_code == 500
    assert failed.json()["error"]["code"] == "internal_error"
    assert "private-fixture" not in failed.text + caplog.text
    assert api_client.get("/unknown").json()["error"]["code"] == "not_found"
    assert api_client.put("/history").json()["error"]["code"] == "method_not_allowed"


def test_storage_errors_are_reported_without_database_details(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(service: Services) -> None:
        raise SQLAlchemyError("private-fixture filesystem detail")

    monkeypatch.setattr(Services, "require_history", fail)
    result = api_client.get("/history")
    assert result.status_code == 503
    assert result.json()["error"]["code"] == "history_unavailable"
    assert "private-fixture" not in result.text


def test_startup_history_failure_does_not_disable_health(backend_settings: Settings) -> None:
    backend_settings.hmac_key_path.write_bytes(b"invalid-key")
    with TestClient(
        create_app(backend_settings), base_url="http://localhost", client=("127.0.0.1", 50000)
    ) as client:
        report = client.get("/health").json()
        assert report["status"] == "degraded"
        assert report["model_ready"] and not report["history_ready"]
        response = client.post("/analyze/url", json={"url": "https://example.org/"})
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "history_unavailable"


def test_key_creation_uses_one_private_key_under_concurrent_startup(
    backend_settings: Settings,
) -> None:
    with ThreadPoolExecutor(max_workers=6) as callers:
        keys = list(callers.map(load_hmac_key, [backend_settings.hmac_key_path] * 6))
    assert len(set(keys)) == 1 and len(keys[0]) == 32
    assert keys[0] == backend_settings.hmac_key_path.read_bytes()
    assert not list(backend_settings.hmac_key_path.parent.glob(".url-key-*"))


def test_submitted_urls_are_never_fetched_stored_or_logged(
    api_client: TestClient,
    backend_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("The backend attempted outbound networking.")

    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)

    url = "http://user-private:pass-private@192.0.2.4/private-path?token=private-fixture"
    with caplog.at_level(logging.DEBUG):
        analysis = api_client.post("/analyze/url", json={"url": url})
        history = api_client.get("/history")
    assert analysis.status_code == history.status_code == 200
    expected = hmac.new(
        backend_settings.hmac_key_path.read_bytes(),
        parse_url(url).normalized.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    record = history.json()["items"][0]
    assert record["url_id"] == expected
    assert set(record) == {
        "scan_id",
        "url_id",
        "risk_score",
        "risk_category",
        "model_version",
        "timestamp",
    }
    with closing(sqlite3.connect(backend_settings.db_path)) as db:
        columns = {column[1] for column in db.execute("PRAGMA table_info(scan_history)")}
        assert columns == set(record)
        assert db.execute("SELECT url_id FROM scan_history").fetchone() == (expected,)
    text = analysis.text + history.text + caplog.text
    db_bytes = backend_settings.db_path.read_bytes()
    for marker in ("user-private", "pass-private", "private-path", "private-fixture", url):
        assert marker not in text
        assert marker.encode() not in db_bytes
