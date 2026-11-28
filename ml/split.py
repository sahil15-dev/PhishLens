"""Create deterministic, stratified partitions with disjoint domain groups."""

import hashlib
from collections.abc import Sequence
from dataclasses import asdict, dataclass

import numpy as np
from numpy.typing import NDArray
from sklearn.model_selection import StratifiedGroupKFold

from ml.data import ClassCounts, Sample

SEED = 967
SPLIT_METHOD = "stratified-group-kfold-5"
type Indices = NDArray[np.intp]


@dataclass(frozen=True, slots=True)
class Partition:
    indices: Indices
    groups: frozenset[str]
    class_counts: ClassCounts

    def summary(self) -> dict[str, object]:
        return {
            "rows": len(self.indices),
            "groups": len(self.groups),
            "class_counts": asdict(self.class_counts),
            "phishing_fraction": self.class_counts.phishing / len(self.indices),
        }


@dataclass(frozen=True, slots=True)
class Split:
    seed: int
    train: Partition
    validation: Partition
    test: Partition

    def partitions(self) -> tuple[tuple[str, Partition], ...]:
        return (("train", self.train), ("validation", self.validation), ("test", self.test))

    def group_manifest(self, dataset_sha256: str) -> dict[str, object]:
        return {
            "method": SPLIT_METHOD,
            "seed": self.seed,
            "dataset_sha256": dataset_sha256,
            "groups": {
                name: sorted(hashlib.sha256(group.encode()).hexdigest() for group in subset.groups)
                for name, subset in self.partitions()
            },
        }


def split_domains(samples: Sequence[Sample], seed: int = SEED) -> Split:
    labels = np.asarray([sample.is_phishing for sample in samples], dtype=np.uint8)
    groups = np.asarray([sample.group.key for sample in samples])
    if len(set(groups)) < 5 or min(np.count_nonzero(labels), np.count_nonzero(labels == 0)) < 5:
        raise ValueError("A five-fold split requires at least five groups and five of each class.")

    splitter = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=seed)
    folds: list[Indices] = [
        indices for _, indices in splitter.split(np.zeros(len(samples)), labels, groups)
    ]

    def partition(indices: Indices) -> Partition:
        positives = int(labels[indices].sum())
        return Partition(
            indices,
            frozenset(str(group) for group in groups[indices]),
            ClassCounts(len(indices) - positives, positives),
        )

    split = Split(
        seed,
        partition(np.sort(np.concatenate(folds[2:]))),
        partition(folds[1]),
        partition(folds[0]),
    )
    used_groups: set[str] = set()
    for _, subset in split.partitions():
        if used_groups.intersection(subset.groups):
            raise RuntimeError("A URL domain group crosses partitions.")
        if not subset.class_counts.legitimate or not subset.class_counts.phishing:
            raise ValueError("At least one partition is missing a class after domain grouping.")
        used_groups.update(subset.groups)
    return split
