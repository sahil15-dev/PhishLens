"""Fit and evaluate the independent email classifier using pinned public benchmarks."""

import argparse
import csv
import json
import math
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

import numpy as np
from scipy.special import expit  # type: ignore[import-untyped]
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from threadpoolctl import threadpool_limits

from ml.calibration_metrics import Labels, Probabilities, operating_point, reliability
from ml.email_data import Message, development_splits, group_messages, load_external, load_ferb
from ml.email_model import EMAIL_OUTPUT, EmailArtifact, load_email_model
from ml.phase2_fit import fit_calibrators, map_probabilities
from scripts.download_email_data import DATA, FILES, MAX_BYTES, checked_digest


def _f1(precision: float, recall: float) -> float:
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def _summary(labels: Labels, scores: Probabilities, threshold: float) -> dict[str, object]:
    point = operating_point(labels, scores, threshold)
    return {
        **asdict(point),
        "f1": _f1(point.precision, point.recall),
        "roc_auc": float(roc_auc_score(labels, scores)),
        "confusion_matrix": [
            [point.true_negatives, point.false_positives],
            [point.false_negatives, point.true_positives],
        ],
    }


def cutoffs(labels: Labels, scores: Probabilities) -> tuple[float, float]:
    grid = [step / 1000 for step in range(1, 1000)]
    points = [operating_point(labels, scores, item) for item in grid]
    best = max(
        range(1, len(points)),
        key=lambda i: (_f1(points[i].precision, points[i].recall), points[i].recall, grid[i]),
    )
    warning = max(
        (grid[i] for i in range(best) if points[i].recall >= 0.90),
        default=0.0,
    )
    return warning, grid[best]


def train_email(
    rows: list[Message],
    external: list[Message],
    output: Path,
    audit: dict[str, int],
    digests: dict[str, str],
) -> dict[str, object]:
    if output.exists():
        raise FileExistsError("Choose a fresh email artifact directory.")
    groups, external_keep = group_messages(rows, external)
    labels = np.asarray([row.label for row in rows], dtype=np.uint8)
    splits = development_splits(labels, groups)
    train, calibration, dev, test = splits.values()

    def texts(indices: np.ndarray[tuple[int, ...], np.dtype[np.intp]]) -> list[str]:
        return [rows[index].text for index in indices]

    fits: dict[Literal[1, 2], tuple[TfidfVectorizer, LogisticRegression]] = {}
    candidate_f1: dict[Literal[1, 2], float] = {}
    orders: tuple[Literal[1, 2], Literal[1, 2]] = (1, 2)
    with threadpool_limits(limits=1):
        for order in orders:
            vectorizer = TfidfVectorizer(
                tokenizer=str.split,
                token_pattern=None,
                lowercase=False,
                ngram_range=(1, order),
                sublinear_tf=True,
                min_df=3,
                max_features=12_000,
            )
            classifier = LogisticRegression(max_iter=1000, solver="liblinear", random_state=4407)
            classifier.fit(vectorizer.fit_transform(texts(train)), labels[train])
            scores = np.asarray(classifier.predict_proba(vectorizer.transform(texts(dev)))[:, 1])
            point = operating_point(labels[dev], scores, 0.5)
            candidate_f1[order] = _f1(point.precision, point.recall)
            fits[order] = (vectorizer, classifier)
        selected = max(candidate_f1, key=lambda order: (candidate_f1[order], -order))
        vectorizer, classifier = fits[selected]

        def logits(messages: list[str]) -> Probabilities:
            return np.asarray(
                classifier.decision_function(vectorizer.transform(messages)), dtype=np.float64
            )

        fitted = fit_calibrators(logits(texts(calibration)), labels[calibration])["sigmoid"]
        from ml.calibration import SigmoidCalibration

        assert isinstance(fitted, SigmoidCalibration)
        dev_scores = map_probabilities(fitted, logits(texts(dev)))
        warning, likely = cutoffs(labels[dev], dev_scores)

        payload = EmailArtifact(
            order=selected,
            intercept=float(classifier.intercept_[0]),
            terms={
                str(term): [float(idf), float(coefficient)]
                for term, idf, coefficient in zip(
                    vectorizer.get_feature_names_out(),
                    vectorizer.idf_,
                    classifier.coef_[0],
                    strict=True,
                )
            },
            slope=fitted.slope,
            offset=fitted.intercept,
            warning=warning,
            likely=likely,
        )

        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output.parent) as scratch:
            staging = Path(scratch) / "run"
            staging.mkdir()
            artifact = staging / "inference.json"
            artifact.write_text(payload.model_dump_json(), encoding="utf-8")
            predictor = load_email_model(artifact)
            expected = logits(texts(dev))
            exported = np.asarray(
                [
                    predictor.intercept + math.fsum(predictor.contributions(message).values())
                    for message in texts(dev)
                ]
            )
            if not np.allclose(exported, expected, rtol=1e-10, atol=1e-10):
                raise ValueError("Email artifact does not reproduce the trained model.")

            def evaluate_partition(messages: list[str], truth: Labels) -> dict[str, object]:
                decisions = logits(messages)
                scores = map_probabilities(fitted, decisions)
                return {
                    "rows": len(truth),
                    "phishing": int(truth.sum()),
                    "likely_only": _summary(truth, scores, likely),
                    "suspicious_or_likely": _summary(truth, scores, warning),
                    "raw": asdict(reliability(truth, np.asarray(expit(decisions)))),
                    "calibrated": asdict(reliability(truth, scores)),
                }

            transfer = [row for row, keep in zip(external, external_keep, strict=True) if keep]
            report: dict[str, object] = {
                "schema_version": 1,
                "model_version": predictor.version,
                "evaluated_at": datetime.now(UTC).isoformat(),
                "classifier": "TF-IDF logistic regression",
                "order": selected,
                "data_sha256": digests,
                "audit": audit,
                "groups": {
                    role: {
                        "rows": len(indices),
                        "groups": len(set(groups[indices].tolist())),
                        "phishing": int(labels[indices].sum()),
                    }
                    for role, indices in splits.items()
                },
                "dev_f1_at_raw_half": {str(key): value for key, value in candidate_f1.items()},
                "thresholds": {"warning": warning, "likely": likely},
                "held_out": evaluate_partition(texts(test), labels[test]),
                "transfer_removed_overlap": len(external) - len(transfer),
                "transfer_templates": len({row.thread for row in transfer}),
                "transfer": evaluate_partition(
                    [row.text for row in transfer],
                    np.asarray([row.label for row in transfer], dtype=np.uint8),
                ),
            }
            (staging / "metrics.json").write_text(
                json.dumps(report, indent=2, allow_nan=False) + "\n",
                encoding="utf-8",
            )
            staging.rename(output)
    return report


def verify_local_inputs(directory: Path) -> dict[str, str]:
    """Verify the pinned local CSVs without parsing them or contacting a publisher."""
    digests = {}
    for _, name, expected in FILES:
        try:
            with (directory / name).open("rb") as file:
                digests[name] = checked_digest(file.read(MAX_BYTES + 1), expected)
        except FileNotFoundError:
            raise ValueError(
                f"Missing verified local input {name!r} in the --data directory."
            ) from None
        except OSError:
            raise ValueError(
                f"Could not read local input {name!r} in the --data directory."
            ) from None
        except ValueError:
            raise ValueError(
                f"Local input {name!r} does not match the pinned Zenodo release."
            ) from None
    return digests


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, default=EMAIL_OUTPUT)
    parser.add_argument(
        "--check-data", action="store_true", help="Verify the local input checksums and exit."
    )
    args = parser.parse_args(argv)
    try:
        digests = verify_local_inputs(args.data)
    except ValueError as exc:
        parser.exit(2, f"Email data unavailable. {exc}\n")
    if args.check_data:
        for name, digest in digests.items():
            print(f"{name} SHA-256 {digest}")
        return
    if args.output.exists():
        parser.exit(2, "Email training requires a fresh --output directory.\n")

    csv.field_size_limit(2_000_000)
    try:
        rows, audit = load_ferb(args.data / "ferb.csv")
        transfer = load_external(
            args.data / "Phishing_validation_emails_v3.csv",
            args.data / "phishing_v3_metadata.csv",
        )
        print(
            f"Audited {len(rows):,} primary rows and {len(transfer):,} transfer rows.", flush=True
        )
        result = train_email(rows, transfer, args.output, audit, digests)
    except (OSError, ValueError, csv.Error) as exc:
        parser.exit(2, f"Email training could not complete. {type(exc).__name__}\n")
    print(f"Email artifact {result['model_version']} and measured metrics saved.")


if __name__ == "__main__":
    main()
