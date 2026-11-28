import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

from ml.calibrate import run_calibration
from ml.calibration import IsotonicCalibration, RiskLevel, RiskThresholds, SigmoidCalibration
from ml.calibration_metrics import (
    LIKELY_PRECISION_TARGET,
    WARNING_RECALL_TARGET,
    operating_point,
    reliability,
    select_thresholds,
)
from ml.data import Dataset, load_dataset
from ml.inference import load_predictor
from ml.phase2_fit import fit_calibrators, map_probabilities, validation_roles
from ml.split import split_domains
from ml.train import train_and_evaluate


@pytest.mark.parametrize(
    ("probability", "level"),
    [
        (0.0, RiskLevel.LOW),
        (0.05999, RiskLevel.LOW),
        (0.06, RiskLevel.SUSPICIOUS),
        (0.81999, RiskLevel.SUSPICIOUS),
        (0.82, RiskLevel.LIKELY),
        (1.0, RiskLevel.LIKELY),
    ],
)
def test_inclusive_thresholds(probability: float, level: RiskLevel) -> None:
    assert RiskThresholds(0.06, 0.82).classify(probability) == level


@pytest.mark.parametrize(("warning", "likely"), [(0.2, 0.2), (0.5, 0.1), (-0.1, 0.5), (0.2, 1.1)])
def test_invalid_thresholds(warning: float, likely: float) -> None:
    with pytest.raises(ValueError, match="ordered"):
        RiskThresholds(warning, likely)


def test_probability_maps_interpolate_clip_and_remain_monotone() -> None:
    mapping = IsotonicCalibration((-2, 0, 3), (0.1, 0.3, 0.8))
    assert mapping.probability(-100) == 0.1
    assert mapping.probability(-1) == pytest.approx(0.2)
    assert mapping.probability(3) == 0.8
    assert mapping.probability(100) == 0.8
    sigmoid = SigmoidCalibration(0.8, 0)
    assert sigmoid.probability(0) == 0.5
    assert sigmoid.probability(-10000) == 0
    assert sigmoid.probability(10000) == 1
    for candidate in fit_calibrators(
        np.array([-4.0, -3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0, 4.0]),
        np.array([0, 0, 0, 1, 0, 1, 0, 1, 1], dtype=np.uint8),
    ).values():
        mapped = map_probabilities(candidate, np.linspace(-8, 8, dtype=np.float64))
        assert np.all((mapped >= 0) & (mapped <= 1))
        assert np.all(np.diff(mapped) >= 0)


def test_rejects_invalid_probability_mappings() -> None:
    with pytest.raises(ValueError, match="increasing"):
        SigmoidCalibration(-1, 0)
    with pytest.raises(ValueError, match="ordered"):
        IsotonicCalibration((0, 1, 1), (0.1, 0.2, 0.3))
    with pytest.raises(ValueError, match="ordered"):
        IsotonicCalibration((0, 1), (0.9, 0.1))


def test_brier_and_reliability_bins_handle_endpoints_and_empty_bins() -> None:
    labels = np.array([0, 1, 1, 0], dtype=np.uint8)
    scores = np.array([0.0, 0.2, 0.8, 1.0])
    result = reliability(labels, scores)
    assert result.brier == pytest.approx((0 + 0.64 + 0.04 + 1) / 4)
    assert result.bins[0].count == 1
    assert result.bins[-1].observed_fraction == 0.0
    assert result.bins[2].mean_probability == 0.2
    assert result.bins[1].count == 0
    assert result.bins[1].mean_probability is None
    with pytest.raises(ValueError, match="probabilities"):
        reliability(labels, np.array([0.0, 1.0, np.nan, 0.0]))


def test_threshold_choice_reduces_misses_and_respects_ties() -> None:
    labels = np.array([0] * 100 + [1] * 100, dtype=np.uint8)
    scores = np.array([0.09] * 96 + [0.3] * 4 + [0.3] * 25 + [0.8] * 75)
    thresholds = select_thresholds(labels, scores)
    assert thresholds == RiskThresholds(0.3, 0.8)
    warn = operating_point(labels, scores, thresholds.warning)
    high = operating_point(labels, scores, thresholds.likely)
    assert warn.recall >= WARNING_RECALL_TARGET
    assert warn.false_positive_rate == pytest.approx(0.04)
    assert high.precision >= LIKELY_PRECISION_TARGET
    assert warn.false_negatives < high.false_negatives


@pytest.fixture
def dataset(tmp_path: Path) -> Dataset:
    path = tmp_path / "synthetic.csv"
    rows = ["URL,label"]
    for index in range(60):
        rows.extend(
            [
                f"https://www.group{index:02}.example/,1",
                f"http://auth.group{index:02}.example/verify-login?ref=z%2F{index:02},0",
            ]
        )
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return load_dataset(path)


def test_calibration_roles_are_deterministic_and_domain_disjoint(dataset: Dataset) -> None:
    original = split_domains(dataset.samples)
    labels = np.array([sample.is_phishing for sample in dataset.samples], dtype=np.uint8)
    roles = validation_roles(dataset.samples, labels, original.validation)
    repeated = validation_roles(dataset.samples, labels, original.validation)
    covered: set[str] = set()
    for name, partition in roles.items():
        assert partition.groups.isdisjoint(covered | original.train.groups | original.test.groups)
        assert partition.summary() == repeated[name].summary()
        np.testing.assert_array_equal(partition.indices, repeated[name].indices)
        covered.update(partition.groups)
    assert covered == original.validation.groups


def test_offline_end_to_end_calibration_and_reports(dataset: Dataset, tmp_path: Path) -> None:
    baseline, output = tmp_path / "phase1", tmp_path / "phase2"
    train_and_evaluate(dataset, baseline, {"name": "synthetic fixture"})
    report = run_calibration(dataset, baseline, output)
    saved = json.loads((output / "calibration_metrics.json").read_text(encoding="utf-8"))
    assert report["model_version"] == saved["model_version"]
    assert saved["groups_are_disjoint"]
    assert set(saved["method_selection"]) == {"raw", "sigmoid", "isotonic"}
    method = saved["calibration_method"]
    assert (
        saved["method_selection"][method]["brier"]
        <= saved["method_selection"][({"sigmoid", "isotonic"} - {method}).pop()]["brier"]
    )
    assert set(saved["test"]["reliability"]) == {"raw", method}
    artifact = output / "inference.json"
    assert saved["inference_sha256"] == hashlib.sha256(artifact.read_bytes()).hexdigest()
    assert ET.parse(output / "reliability.svg").getroot().tag.endswith("svg")
    predictor = load_predictor(artifact)
    predicted = predictor.predict("https://outside.example/verify")
    assert predicted.model_version == saved["model_version"]
    assert 0 <= predicted.risk_score <= 100
    with pytest.raises(FileExistsError, match="already exists"):
        run_calibration(dataset, baseline, output)
