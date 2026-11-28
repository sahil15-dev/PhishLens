import json
import socket
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
from numpy.testing import assert_array_equal

from ml.data import Dataset, load_dataset
from ml.features import FEATURE_VERSION, InvalidURL
from ml.metrics import evaluate
from ml.model import load_model
from ml.split import split_domains
from ml.train import train_and_evaluate


@pytest.fixture
def dataset(tmp_path: Path) -> Dataset:
    path = tmp_path / "fixture.csv"
    rows = ["URL,label"]
    for index in range(40):
        rows.extend(
            [
                f"https://www.unit{index}.example/,1",
                f"http://auth.unit{index}.example/verify-login?ref=z%2F{index},0",
            ]
        )
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return load_dataset(path)


def test_split_is_group_disjoint_and_reproducible(dataset: Dataset) -> None:
    first = split_domains(dataset.samples)
    repeated = split_domains(dataset.samples)
    digest = dataset.audit.sha256
    assert first.group_manifest(digest) == repeated.group_manifest(digest)
    all_indices: set[int] = set()
    all_groups: set[str] = set()
    for (_, subset), (_, other) in zip(first.partitions(), repeated.partitions(), strict=True):
        assert subset.groups.isdisjoint(all_groups)
        assert all_indices.isdisjoint(subset.indices)
        assert_array_equal(subset.indices, other.indices)
        assert len(subset.indices) == 2 * len(subset.groups)
        assert subset.class_counts.legitimate == subset.class_counts.phishing
        all_indices.update(subset.indices)
        all_groups.update(subset.groups)
    assert all_indices == set(range(len(dataset.samples)))


def test_metric_sanity_checks() -> None:
    labels = np.array([0, 0, 0, 1], dtype=np.uint8)
    benign = evaluate(labels, np.zeros(4))
    phishing = evaluate(labels, np.ones(4))
    assert benign.confusion_matrix == ((3, 0), (1, 0))
    assert benign.precision == benign.recall == benign.f1 == 0
    assert phishing.confusion_matrix == ((0, 3), (0, 1))
    assert phishing.precision == 0.25
    assert phishing.recall == 1.0
    assert phishing.f1 == 0.4
    assert benign.roc_auc == phishing.roc_auc == 0.5
    undefined = evaluate(np.zeros(2, dtype=np.uint8), np.array([0.5, 0.5]))
    assert undefined.roc_auc is None
    assert undefined.confusion_matrix == ((2, 0), (0, 0))


def test_train_score_and_artifacts_offline(
    dataset: Dataset, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("Training and inference must not call the network.")

    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)

    output = tmp_path / "run"
    train_and_evaluate(dataset, output, {"name": "synthetic fixture"})
    report = json.loads((output / "metrics.json").read_text(encoding="utf-8"))
    assert report["schema_version"] == 1
    assert report["dataset"]["source"]["name"] == "synthetic fixture"
    assert report["feature_version"] == FEATURE_VERSION
    assert report["score_type"] == "uncalibrated"
    assert report["split"]["groups_are_disjoint"]
    validation = report["validation"]
    assert set(validation) == {"logistic_regression", "hist_gradient_boosting"}
    winner = report["model_name"]
    assert winner == max(validation, key=lambda name: validation[name]["f1"])
    metrics = report["test"]
    (tn, fp), (fn, tp) = metrics["confusion_matrix"]
    assert fp == metrics["false_positives"]
    assert fn == metrics["false_negatives"]
    assert tn + fp + fn + tp == report["split"]["test"]["rows"]
    assert {"precision", "recall", "f1", "roc_auc", "class_counts"} <= metrics.keys()

    manifest_text = (output / "split_manifest.json").read_text(encoding="utf-8")
    assert "unit" not in manifest_text
    assert json.loads(manifest_text)["dataset_sha256"] == dataset.audit.sha256
    assert ET.parse(output / "evaluation.svg").getroot().tag.endswith("svg")

    model = load_model(output / "model.joblib")
    assert model.name == winner
    url = "https://outside-training.example/verify?request=23"
    score = model.score(url)
    assert 0 <= score <= 1
    same_url = "HTTPS://OUTSIDE-TRAINING.EXAMPLE:443/verify?request=23"
    assert model.score(url) == model.score(same_url)
    with pytest.raises(InvalidURL):
        model.score("file:///invalid")
    with pytest.raises(FileExistsError, match="already exists"):
        train_and_evaluate(dataset, output, {"name": "synthetic fixture"})
