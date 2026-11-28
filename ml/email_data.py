"""Audit email labels and isolate subject, thread, and lexical duplicate groups."""

import csv
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.model_selection import StratifiedGroupKFold

from ml.email_model import prepare_email, subject_text

SEED = 4407
NEAR_DUPLICATE_JACCARD = 0.8
ROLE_NAMES = ("train", "calibration", "development", "test")
type Index = NDArray[np.intp]


@dataclass(frozen=True, slots=True)
class Message:
    text: str
    label: int
    subject: str = ""
    thread: str = ""


def load_ferb(path: Path) -> tuple[list[Message], dict[str, int]]:
    """Read the subject, body, thread, and binary label from the FERB CSV."""
    raw = empty = 0
    buckets: dict[str, list[Message]] = defaultdict(list)
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {"subject", "body", "original_filename", "label"}
        if not required <= set(reader.fieldnames or ()):
            raise ValueError("FERB is missing documented fields.")
        for row in reader:
            raw += 1
            label = row["label"]
            if label not in {"0", "1"}:
                raise ValueError("Unexpected FERB label.")
            subject = row["subject"] or ""
            text = prepare_email(subject, row["body"] or "")
            if not text:
                empty += 1
                continue
            thread = (row["original_filename"] or "").strip().casefold()
            buckets[text].append(Message(text, int(label), subject_text(subject), thread))
    rows = []
    exact = conflicts = 0
    for messages in buckets.values():
        if len({message.label for message in messages}) > 1:
            conflicts += len(messages)
        else:
            exact += len(messages) - 1
            rows.append(messages[0])
    return rows, {
        "raw": raw,
        "empty": empty,
        "duplicates": exact,
        "conflicting_rows": conflicts,
        "retained": len(rows),
    }


def load_external(path: Path, metadata: Path) -> list[Message]:
    labels = {"Safe Email": 0, "Phishing Email": 1}
    with (
        path.open(encoding="utf-8-sig", newline="") as data,
        metadata.open(encoding="utf-8-sig", newline="") as meta,
    ):
        result = []
        for index, (row, tags) in enumerate(
            zip(csv.DictReader(data), csv.DictReader(meta), strict=True), 1
        ):
            name = row["Email Type"]
            if tags["record_id"] != str(index) or tags["email_type"] != name or name not in labels:
                raise ValueError("External benchmark metadata does not match its message rows.")
            if tags["source_category"] == "original_v1":
                continue
            if tags["source_category"] != "generated_v3" or not tags["template_id"]:
                raise ValueError("Unknown external benchmark provenance.")
            result.append(
                Message(
                    prepare_email("", row["Email Text"]), labels[name], thread=tags["template_id"]
                )
            )
    return result


def group_messages(rows: list[Message], external: list[Message]) -> tuple[Index, NDArray[np.bool_]]:
    """Group similar messages and flag held-out records related to the primary corpus."""
    texts = [row.text for row in rows + external]
    parents = list(range(len(texts)))

    def root(index: int) -> int:
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    def merge(left: int, right: int) -> None:
        first, second = root(left), root(right)
        parents[max(first, second)] = min(first, second)

    keys: dict[tuple[str, str], int] = {}
    for index, msg in enumerate(rows):
        for key in (("subject", msg.subject), ("thread", msg.thread)):
            if key[1]:
                merge(index, keys.setdefault(key, index))

    overlaps: set[int] = set()

    def relate(left: int, right: int) -> None:
        if min(left, right) < len(rows) <= max(left, right):
            overlaps.add(max(left, right))
        else:
            merge(left, right)

    exact: dict[str, int] = {}
    for index, text in enumerate(texts):
        relate(index, exact.setdefault(text, index))

    if any(text.count(" ") >= 2 for text in texts):
        matrix = (
            CountVectorizer(
                binary=True,
                tokenizer=str.split,
                token_pattern=None,
                ngram_range=(3, 3),
                dtype=np.int32,
            )
            .fit_transform(texts)
            .tocsr()
        )
        counts = np.asarray(matrix.getnnz(axis=1))
        transposed = matrix.T.tocsr()
        for start in range(0, len(texts), 128):
            product = (matrix[start : start + 128] @ transposed).tocoo()
            first = product.row + start
            second = product.col
            union = counts[first] + counts[second] - product.data
            near = (first > second) & (product.data >= NEAR_DUPLICATE_JACCARD * union)
            for left, right in zip(first[near], second[near], strict=True):
                relate(int(left), int(right))

    groups = np.asarray([root(index) for index in range(len(texts))], dtype=np.intp)
    excluded = {root(index) for index in overlaps}
    retained = np.asarray(
        [int(group) not in excluded for group in groups[len(rows) :]], dtype=np.bool_
    )
    return groups[: len(rows)], retained


def development_splits(
    labels: NDArray[np.uint8],
    groups: Index,
    seed: int = SEED,
) -> dict[str, Index]:
    folds = [
        indices
        for _, indices in StratifiedGroupKFold(
            n_splits=5,
            shuffle=True,
            random_state=seed,
        ).split(np.zeros(len(labels)), labels, groups)
    ]
    test, dev, *fit = folds
    calibration, development = [
        dev[indices]
        for _, indices in StratifiedGroupKFold(
            n_splits=2,
            shuffle=True,
            random_state=seed + 1,
        ).split(np.zeros(len(dev)), labels[dev], groups[dev])
    ]
    splits = dict(
        zip(ROLE_NAMES, [np.sort(np.concatenate(fit)), calibration, development, test], strict=True)
    )
    seen: set[int] = set()
    for indices in splits.values():
        actual = set(groups[indices].tolist())
        if len(set(labels[indices].tolist())) != 2 or seen & actual:
            raise ValueError(
                "Email training requires disjoint groups and both labels in every role."
            )
        seen.update(actual)
    return splits
