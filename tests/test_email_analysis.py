import socket
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from ml.email_data import Message, development_splits, group_messages, load_ferb
from ml.email_model import EmailArtifact, load_email_model, prepare_email
from ml.inference import ModelArtifactError
from ml.train_email import main, train_email


def test_offline_email_features_exclude_html_runtime_and_identifiers() -> None:
    value = prepare_email(
        "Re: Account notice",
        (
            "<style>.hidden {color:red}</style><script>hidden script</script>"
            "<p>Review https://example.test/code and reply to person@example.test</p>"
        ),
    )
    assert value == "account notice review urlmarker and reply to addressmarker"


def test_duplicate_and_provenance_audit(tmp_path: Path) -> None:
    source = tmp_path / "ferb.csv"
    source.write_text(
        "subject,body,original_filename,label\n"
        "Re: Account,Review,Thread-One,1\n"
        "ACCOUNT,REVIEW,Thread-Two,1\n"
        ",Delivery note,,0\n"
        ",delivery note,,1\n"
        ",,,0\n",
        encoding="utf-8-sig",
    )
    rows, counts = load_ferb(source)
    assert rows == [Message("account review", 1, "account", "thread-one")]
    assert counts == {"raw": 5, "empty": 1, "duplicates": 1, "conflicting_rows": 2, "retained": 1}


@pytest.mark.parametrize("mismatched", [False, True], ids=["missing", "checksum"])
def test_cli_rejects_unavailable_local_data(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], mismatched: bool
) -> None:
    if mismatched:
        (tmp_path / "ferb.csv").write_text("a local fixture", encoding="utf-8")
    out = tmp_path / "output"
    with pytest.raises(SystemExit) as raised:
        main(["--data", str(tmp_path), "--output", str(out), "--check-data"])
    assert raised.value.code == 2
    error = capsys.readouterr().err
    assert "ferb.csv" in error
    assert ("does not match" if mismatched else "Missing verified local input") in error
    assert not out.exists()


def test_near_duplicates_and_subjects_share_groups() -> None:
    prefix = "four five seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen"
    rows = [
        Message(prefix + " first", 0, "agenda"),
        Message(prefix + " different", 0, "changed"),
        Message("meeting ticket status", 0, "agenda"),
        Message("review account settings separately", 1),
    ]
    groups, keep = group_messages(rows, [Message(rows[1].text, 0), Message("separate text", 1)])
    assert groups[0] == groups[1] == groups[2] != groups[3]
    assert keep.tolist() == [False, True]
    assert groups.tolist() == group_messages(rows, [])[0].tolist()


def test_training_calibration_and_artifact_are_reproducible(tmp_path: Path) -> None:
    topics = [
        "ecology",
        "mathematics",
        "history",
        "linguistics",
        "safety",
        "mechanics",
        "logistics",
        "cooking",
        "biology",
        "ecology",
        "milling",
        "carving",
        "chemistry",
        "agriculture",
        "harvest",
        "library",
        "algebra",
        "robotics",
        "nursing",
        "surgery",
        "forest",
        "scaling",
        "logistics",
        "geology",
        "mechanics",
        "marble",
        "pottery",
        "physics",
        "sketching",
        "cycling",
        "sporting",
        "charity",
        "hiking",
        "snorkeling",
        "gardening",
        "sampling",
        "rafting",
        "brewing",
        "writing",
        "poetry",
        "accounting",
        "banking",
        "storms",
        "rivers",
        "coast",
        "ocean",
        "surfing",
        "diving",
        "aerospace",
        "robotics",
    ]
    rows = []
    for index, topic in enumerate(topics):
        suffix = f"{topic} {topics[(index * 7 + 11) % len(topics)]}"
        rows.extend(
            [
                Message("agenda colleagues meeting " + suffix, 0, str(index)),
                Message("urgent verify password " + suffix, 1, str(index)),
            ]
        )
    external = [
        Message("route notice on schedules", 0, thread="safe"),
        Message("payment request for verification", 1, thread="positive"),
    ]
    paths = [tmp_path / "first", tmp_path / "second"]
    for path in paths:
        report = train_email(rows, external, path, {"retained": len(rows)}, {})
        assert set(report) >= {"held_out", "transfer", "thresholds"}
    assert (paths[0] / "inference.json").read_bytes() == (paths[1] / "inference.json").read_bytes()
    model = load_email_model(paths[0] / "inference.json")
    output = model.predict("", "urgent verify password")
    assert 0 <= output.probability <= 1
    assert any(reason.feature == "credential_wording" for reason in output.reasons)
    groups, _ = group_messages(rows, external)
    splits = development_splits(
        np.asarray([message.label for message in rows], dtype=np.uint8), groups
    )
    assert sum(len(set(groups[indices])) for indices in splits.values()) == len(set(groups))


def test_email_api_keeps_content_out_of_history_and_logs(
    backend_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    artifact = EmailArtifact(
        order=1,
        intercept=-1.0,
        terms={"verify": [1.0, 4.0]},
        slope=1.0,
        offset=0.0,
        warning=0.25,
        likely=0.75,
    )
    backend_settings.email_model_path.write_text(artifact.model_dump_json(), encoding="utf-8")
    with TestClient(
        create_app(backend_settings), base_url="http://localhost", client=("127.0.0.1", 50000)
    ) as client:

        def no_network(*args: object, **kwargs: object) -> None:
            pytest.fail("Email inference attempted network access.")

        monkeypatch.setattr(socket, "getaddrinfo", no_network)
        monkeypatch.setattr(socket.socket, "connect", no_network)
        marker = "email-private-fixture"
        with caplog.at_level("DEBUG"):
            response = client.post(
                "/analyze/email",
                json={
                    "subject": marker,
                    "sender": marker + "@example.test",
                    "body": "verify <img src='https://example.test/asset'>",
                },
            )
            assert response.status_code == 200
            result = response.json()
            assert result["risk_category"] == "Likely Phishing"
            assert "Credential" in result["explanations"][0]
            assert "scan_id" not in result
            assert marker not in response.text + caplog.text
            assert client.get("/history").json()["total"] == 0
            assert client.get("/health").json()["email_model_ready"]
        assert marker.encode() not in backend_settings.db_path.read_bytes()


@pytest.mark.parametrize(
    ("payload", "status"),
    [
        ({"body": ""}, 422),
        ({"body": "verify", "sender": "invalid sender"}, 422),
        ({"body": "x" * 12_001}, 422),
        ({"body": "x" * 65_536}, 413),
        ({"body": "verify", "headers": {"untrusted": "extra field"}}, 422),
    ],
    ids=["blank", "sender", "field-limit", "body-limit", "extra-field"],
)
def test_email_request_limits(
    api_client: TestClient, payload: dict[str, object], status: int
) -> None:
    assert api_client.post("/analyze/email", json=payload).status_code == status


def test_email_unavailable_and_corrupt_artifact(api_client: TestClient, tmp_path: Path) -> None:
    response = api_client.post("/analyze/email", json={"body": "verify account"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "email_model_unavailable"
    assert api_client.get("/model/metrics/email").status_code == 503
    path = tmp_path / "unknown.json"
    path.write_bytes(b"\x80\x04K\x01.")
    with pytest.raises(ModelArtifactError):
        load_email_model(path)
