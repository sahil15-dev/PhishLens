"""Train on grouped URLs, select on validation, and evaluate the winning model once."""

import argparse
import csv
import json
import platform
import sys
from collections.abc import Mapping
from dataclasses import asdict
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
from pandas import DataFrame
from threadpoolctl import threadpool_limits

from ml.data import Dataset, load_dataset, verify_uci_release
from ml.features import FEATURE_COLUMNS, FEATURE_VERSION
from ml.metrics import Evaluation, evaluate, evaluation_chart
from ml.model import DEFAULT_THRESHOLD, ModelBundle, candidates, feature_frame, phishing_scores
from ml.source import DEFAULT_DATA, UCI_SOURCE
from ml.split import SEED, SPLIT_METHOD, Indices, split_domains

DEFAULT_OUTPUT = Path("ml") / "artifacts"
METRICS_VERSION = 1
RUNTIME_PACKAGES = (
    "phishlens",
    "idna",
    "joblib",
    "numpy",
    "pandas",
    "scikit-learn",
    "scipy",
    "threadpoolctl",
    "tldextract",
)


def train_and_evaluate(
    dataset: Dataset, output: Path, source: Mapping[str, str], seed: int = SEED
) -> dict[str, object]:
    if output.exists():
        raise FileExistsError("The artifact directory already exists. Choose a fresh path.")
    split = split_domains(dataset.samples, seed)
    labels = np.array([sample.is_phishing for sample in dataset.samples], dtype=np.uint8)

    def frame(indices: Indices) -> DataFrame:
        return feature_frame(dataset.samples[index].url for index in indices)

    train_frame = frame(split.train.indices)
    valid_frame = frame(split.validation.indices)
    train_labels = labels[split.train.indices]
    valid_labels = labels[split.validation.indices]
    pipelines = candidates(seed)
    validation: dict[str, Evaluation] = {}
    with threadpool_limits(limits=1):
        for name, pipeline in pipelines.items():
            pipeline.fit(train_frame, train_labels)
            validation[name] = evaluate(valid_labels, phishing_scores(pipeline, valid_frame))
        # Candidate insertion order breaks F1 ties in favor of the simpler classifier.
        selected = max(validation, key=lambda name: validation[name].f1)
        winner = pipelines[selected]
        test_frame = frame(split.test.indices)
        test = evaluate(labels[split.test.indices], phishing_scores(winner, test_frame))

    report: dict[str, object] = {
        "schema_version": METRICS_VERSION,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "dataset": {"source": dict(source), **asdict(dataset.audit)},
        "split": {
            "method": SPLIT_METHOD,
            "seed": seed,
            "groups_are_disjoint": True,
            **{name: subset.summary() for name, subset in split.partitions()},
        },
        "feature_version": FEATURE_VERSION,
        "feature_columns": FEATURE_COLUMNS,
        "model_name": selected,
        "selection_metric": "validation_f1",
        "positive_class": "phishing",
        "score_type": "uncalibrated",
        "threshold_rule": "score > threshold",
        "threshold": DEFAULT_THRESHOLD,
        "confusion_matrix_labels": ["legitimate", "phishing"],
        "environment": {
            "python": platform.python_version(),
            "platform": sys.platform,
            "machine": platform.machine(),
            "training_threads": 1,
            "packages": {name: version(name) for name in RUNTIME_PACKAGES},
        },
        "validation": {name: asdict(result) for name, result in validation.items()},
        "validation_sanity_checks": {
            "all_legitimate": asdict(evaluate(valid_labels, np.zeros(len(valid_labels)))),
            "all_phishing": asdict(evaluate(valid_labels, np.ones(len(valid_labels)))),
        },
        "test": asdict(test),
    }

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as directory:
        staging = Path(directory) / "run"
        staging.mkdir()
        (staging / "metrics.json").write_text(
            json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        (staging / "split_manifest.json").write_text(
            json.dumps(split.group_manifest(dataset.audit.sha256), indent=2) + "\n",
            encoding="utf-8",
        )
        chart = evaluation_chart(validation, test)
        (staging / "evaluation.svg").write_text(chart, encoding="utf-8")
        joblib.dump(ModelBundle(selected, FEATURE_VERSION, winner), staging / "model.joblib")
        if output.exists():
            raise FileExistsError("The artifact directory already exists. Choose a fresh path.")
        staging.rename(output)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if not args.data.is_file():
        parser.error("PhiUSIIL CSV is missing. Run python -m scripts.download_data first.")
    if args.output.exists():
        parser.error("Artifact directory already exists. Pass --output with a fresh path.")
    try:
        dataset = load_dataset(args.data)
        verify_uci_release(dataset.audit)
        print(
            f"Prepared {dataset.audit.retained_rows:,} of {dataset.audit.raw_rows:,} URLs.",
            flush=True,
        )
        report = train_and_evaluate(dataset, args.output, UCI_SOURCE)
    except (ValueError, OSError, csv.Error) as exc:
        print(f"Training failed: {exc}", file=sys.stderr)
        return 1
    print(f"Selected {report['model_name']} on validation F1. Artifacts saved to {args.output}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
