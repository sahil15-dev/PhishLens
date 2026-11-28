"""Calibrate the selected Phase 1 model and evaluate frozen choices on the original test."""

import argparse
import csv
import hashlib
import json
import math
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
from pandas import DataFrame
from scipy.special import expit  # type: ignore[import-untyped]
from threadpoolctl import threadpool_limits

from ml.calibration_metrics import (
    LIKELY_PRECISION_TARGET,
    THRESHOLD_STEPS,
    WARNING_FPR_BUDGET,
    WARNING_RECALL_TARGET,
    Labels,
    Probabilities,
    operating_point,
    reliability,
    reliability_chart,
    select_thresholds,
)
from ml.data import Dataset, load_dataset, verify_uci_release
from ml.features import FEATURE_COLUMNS, FEATURE_VERSION
from ml.inference import DEFAULT_BUNDLE, LinearURLModel, load_predictor
from ml.metrics import evaluate
from ml.model import DEFAULT_THRESHOLD, candidates, feature_frame
from ml.phase2_fit import (
    VALIDATION_SEED,
    bundle_payload,
    export_linear,
    fit_calibrators,
    map_probabilities,
    validation_roles,
)
from ml.source import DEFAULT_DATA
from ml.split import SEED, Indices, split_domains
from ml.train import DEFAULT_OUTPUT, RUNTIME_PACKAGES


def _json_file(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _commit_json(path: Path, payload: object) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )


def _failure_profile(frame: DataFrame, labels: Labels, raw: Probabilities) -> dict[str, object]:
    missed = (labels == 1) & (raw <= DEFAULT_THRESHOLD)
    caught = (labels == 1) & (raw > DEFAULT_THRESHOLD)
    result: dict[str, object] = {}
    for key, mask in (("missed", missed), ("caught", caught)):
        examples = frame.loc[mask]
        result[key] = {
            "rows": len(examples),
            "median_url_length": float(examples["url_length"].median()) if len(examples) else None,
            "https_fraction": float(examples["uses_https"].mean()) if len(examples) else None,
            "root_path_no_query_fraction": (
                float(((examples["path_depth"] == 0) & (examples["query_length"] == 0)).mean())
                if len(examples)
                else None
            ),
        }
    return result


def _check_export(linear: LinearURLModel, frame: DataFrame, logits: Probabilities) -> None:
    from_model = np.fromiter(
        (
            math.fsum(
                [
                    linear.intercept,
                    *(
                        term.log_odds
                        for term in linear.contributions(
                            dict(zip(FEATURE_COLUMNS, row, strict=True))
                        )
                    ),
                ]
            )
            for row in frame.itertuples(index=False, name=None)
        ),
        dtype=np.float64,
        count=len(logits),
    )
    if not np.allclose(from_model, logits, rtol=1e-10, atol=1e-10):
        raise ValueError("Exported contributions do not reconstruct the fitted model logits.")


def run_calibration(dataset: Dataset, phase1: Path, output: Path) -> dict[str, object]:
    if output.exists():
        raise FileExistsError("The calibration output already exists. Choose a fresh directory.")
    metrics = _json_file(phase1 / "metrics.json")
    manifest = _json_file(phase1 / "split_manifest.json")
    if (
        metrics["dataset"]["sha256"] != dataset.audit.sha256
        or metrics["feature_version"] != FEATURE_VERSION
        or metrics["model_name"] != "logistic_regression"
        or metrics["split"]["seed"] != SEED
    ):
        raise ValueError("Phase 1 results are incompatible with Phase 2 logistic calibration.")
    split = split_domains(dataset.samples)
    if split.group_manifest(dataset.audit.sha256) != manifest:
        raise ValueError("Reproduced Phase 1 groups differ from the saved manifest.")
    labels = np.asarray([sample.is_phishing for sample in dataset.samples], dtype=np.uint8)
    roles = validation_roles(dataset.samples, labels, split.validation)
    fit, selection, tuning = (part.indices for part in roles.values())

    def frame(indices: Indices) -> DataFrame:
        return feature_frame(dataset.samples[index].url for index in indices)

    pipeline = candidates(SEED)["logistic_regression"]
    validation_frame = frame(split.validation.indices)
    validation_labels = labels[split.validation.indices]
    with threadpool_limits(limits=1):
        pipeline.fit(frame(split.train.indices), labels[split.train.indices])
        validation_logits = np.asarray(
            pipeline.decision_function(validation_frame), dtype=np.float64
        )
        raw_validation = np.asarray(expit(validation_logits), dtype=np.float64)
        replay = json.loads(json.dumps(asdict(evaluate(validation_labels, raw_validation))))
        if replay != metrics["validation"]["logistic_regression"]:
            raise ValueError("Refit did not reproduce Phase 1 validation metrics.")
        linear = export_linear(pipeline)
        _check_export(linear, validation_frame, validation_logits)

        # Partition.indices are sorted original row indices, aligned with validation_frame.
        fit_rows = np.searchsorted(split.validation.indices, fit)
        selection_rows = np.searchsorted(split.validation.indices, selection)
        tuning_rows = np.searchsorted(split.validation.indices, tuning)
        maps = fit_calibrators(validation_logits[fit_rows], labels[fit])
        comparison = {"raw": reliability(labels[selection], raw_validation[selection_rows])}
        for name, calibrator in maps.items():
            probability = map_probabilities(calibrator, validation_logits[selection_rows])
            comparison[name] = reliability(labels[selection], probability)
        method = min(maps, key=lambda name: comparison[name].brier)
        tuning_scores = map_probabilities(maps[method], validation_logits[tuning_rows])
        thresholds = select_thresholds(labels[tuning], tuning_scores)

        def policy(labels: Labels, raw: Probabilities, scores: Probabilities) -> dict[str, object]:
            warn = operating_point(labels, scores, thresholds.warning)
            likely = operating_point(labels, scores, thresholds.likely)
            return {
                "phase1_raw_0_5": asdict(operating_point(labels, raw, 0.5, inclusive=False)),
                "suspicious_or_likely": asdict(warn),
                "likely_only": asdict(likely),
                "risk_level_counts": {
                    "Low Risk": warn.true_negatives + warn.false_negatives,
                    "Suspicious": (
                        warn.true_positives
                        + warn.false_positives
                        - likely.true_positives
                        - likely.false_positives
                    ),
                    "Likely Phishing": likely.true_positives + likely.false_positives,
                },
            }

        tuning_result = policy(labels[tuning], raw_validation[tuning_rows], tuning_scores)
        warning = operating_point(labels[tuning], tuning_scores, thresholds.warning)
        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output.parent) as directory:
            staging = Path(directory) / "run"
            staging.mkdir()
            bundle = staging / "inference.json"
            _commit_json(bundle, bundle_payload(linear, method, maps[method], thresholds))
            predictor = load_predictor(bundle)
            bundle_sha256 = hashlib.sha256(bundle.read_bytes()).hexdigest()

            # Model, method and thresholds are serialized and fixed before test scoring.
            test_labels = labels[split.test.indices]
            test_logits = np.asarray(
                pipeline.decision_function(frame(split.test.indices)), dtype=np.float64
            )
            raw_test = np.asarray(expit(test_logits), dtype=np.float64)
            calibrated_test = map_probabilities(predictor.calibrator, test_logits)
            final = {
                "raw": reliability(test_labels, raw_test),
                method: reliability(test_labels, calibrated_test),
            }
            report: dict[str, object] = {
                "schema_version": 1,
                "created_at_utc": datetime.now(UTC).isoformat(),
                "dataset_sha256": dataset.audit.sha256,
                "model_version": predictor.model_version,
                "feature_version": FEATURE_VERSION,
                "inference_sha256": bundle_sha256,
                "phase1_split_seed": SEED,
                "phase2_validation_seed": VALIDATION_SEED,
                "packages": {package: version(package) for package in RUNTIME_PACKAGES},
                "partitions": {
                    "train": split.train.summary(),
                    **{name: subset.summary() for name, subset in roles.items()},
                    "test": split.test.summary(),
                },
                "groups_are_disjoint": True,
                "phase1_refit_validation": replay,
                "validation_false_negative_profile": _failure_profile(
                    validation_frame, validation_labels, raw_validation
                ),
                "method_selection": {name: asdict(result) for name, result in comparison.items()},
                "calibration_method": method,
                "thresholds": asdict(thresholds),
                "threshold_policy": {
                    "rule": "probability >= threshold",
                    "warning_recall_target": WARNING_RECALL_TARGET,
                    "warning_fpr_budget": WARNING_FPR_BUDGET,
                    "warning_fpr_budget_met": warning.false_positive_rate <= WARNING_FPR_BUDGET,
                    "likely_precision_target": LIKELY_PRECISION_TARGET,
                    "grid_step": 1 / THRESHOLD_STEPS,
                },
                "threshold_tuning": tuning_result,
                "test": {
                    "reliability": {name: asdict(result) for name, result in final.items()},
                    "operating_points": policy(test_labels, raw_test, calibrated_test),
                },
            }
            _commit_json(staging / "calibration_metrics.json", report)
            (staging / "reliability.svg").write_text(
                reliability_chart(comparison, final), encoding="utf-8"
            )
            staging.rename(output)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--phase1", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_BUNDLE.parent)
    args = parser.parse_args()
    try:
        data = load_dataset(args.data)
        verify_uci_release(data.audit)
        print(
            f"Verified {data.audit.retained_rows:,} retained URLs. Rebuilding Phase 1 split.",
            flush=True,
        )
        report = run_calibration(data, args.phase1, args.output)
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
        print(f"Calibration failed: {exc}", file=sys.stderr)
        return 1
    print(f"Selected {report['calibration_method']}. Artifacts saved to {args.output}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
