"""Read the PhiUSIIL URL and label columns and audit all exclusions."""

import csv
import hashlib
import io
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from ml.features import DomainGroup, InvalidURL, ParsedURL, domain_group, parse_url

type Label = Literal[0, 1]


def phiusiil_label(value: str) -> Label:
    if value == "0":
        return 1
    if value == "1":
        return 0
    raise ValueError("PhiUSIIL labels must be 0 or 1.")


@dataclass(frozen=True, slots=True)
class ClassCounts:
    legitimate: int
    phishing: int


@dataclass(frozen=True, slots=True)
class Sample:
    url: ParsedURL
    is_phishing: Label
    group: DomainGroup


@dataclass(frozen=True, slots=True)
class DatasetAudit:
    sha256: str
    raw_rows: int
    raw_class_counts: ClassCounts
    invalid_url_rows: int
    exact_duplicate_rows: int
    normalized_duplicate_rows: int
    conflicting_urls: int
    conflicting_rows: int
    retained_rows: int
    retained_class_counts: ClassCounts
    grouping_rows: dict[str, int]


@dataclass(frozen=True, slots=True)
class Dataset:
    samples: list[Sample]
    audit: DatasetAudit


@dataclass(slots=True)
class _Bucket:
    url: ParsedURL
    variants: dict[Label, set[str]] = field(default_factory=dict)
    rows: int = 0


def load_dataset(path: Path) -> Dataset:
    counts: Counter[Label] = Counter()
    buckets: dict[str, _Bucket] = {}
    invalid_rows = 0
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        stream.seek(0)
        with io.TextIOWrapper(stream, encoding="utf-8-sig", newline="") as text:
            reader = csv.reader(text, strict=True)
            header = next(reader, [])
            if header.count("URL") != 1 or header.count("label") != 1:
                raise ValueError("CSV must have exactly one URL column and one label column.")
            url_column, label_column = header.index("URL"), header.index("label")
            for row in reader:
                if len(row) != len(header):
                    raise ValueError(f"Unexpected CSV field count at line {reader.line_num}.")
                try:
                    label = phiusiil_label(row[label_column])
                except ValueError:
                    message = f"Unexpected PhiUSIIL label at line {reader.line_num}."
                    raise ValueError(message) from None
                counts[label] += 1
                raw_url = row[url_column]
                try:
                    url = parse_url(raw_url)
                except InvalidURL:
                    invalid_rows += 1
                    continue
                bucket = buckets.get(url.normalized)
                if bucket is None:
                    buckets[url.normalized] = bucket = _Bucket(url)
                bucket.variants.setdefault(label, set()).add(raw_url)
                bucket.rows += 1

    exact = normalized = conflicts = conflict_rows = 0
    retained: Counter[Label] = Counter()
    grouping_rows: Counter[str] = Counter()
    samples: list[Sample] = []
    for bucket in buckets.values():
        if len(bucket.variants) > 1:
            conflicts += 1
            conflict_rows += bucket.rows
            continue
        label, variants = next(iter(bucket.variants.items()))
        exact += bucket.rows - len(variants)
        normalized += len(variants) - 1
        group = domain_group(bucket.url)
        samples.append(Sample(bucket.url, label, group))
        retained[label] += 1
        grouping_rows[group.method] += 1

    return Dataset(
        samples,
        DatasetAudit(
            sha256=digest,
            raw_rows=counts.total(),
            raw_class_counts=ClassCounts(counts[0], counts[1]),
            invalid_url_rows=invalid_rows,
            exact_duplicate_rows=exact,
            normalized_duplicate_rows=normalized,
            conflicting_urls=conflicts,
            conflicting_rows=conflict_rows,
            retained_rows=len(samples),
            retained_class_counts=ClassCounts(retained[0], retained[1]),
            grouping_rows=dict(sorted(grouping_rows.items())),
        ),
    )


def verify_uci_release(audit: DatasetAudit) -> None:
    if audit.raw_class_counts != ClassCounts(legitimate=134850, phishing=100945):
        raise ValueError("CSV class counts differ from the documented UCI PhiUSIIL release.")
