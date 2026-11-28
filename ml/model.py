"""Build offline classifiers and score an HTTP(S) URL with a trusted local model."""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from numpy.typing import NDArray
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml.features import (
    FEATURE_COLUMNS,
    FEATURE_VERSION,
    NUMERIC_FEATURES,
    ParsedURL,
    features_from_parsed,
    parse_url,
)

DEFAULT_THRESHOLD = 0.5
type Scores = NDArray[np.float64]


def feature_frame(urls: Iterable[ParsedURL]) -> pd.DataFrame:
    return pd.DataFrame([features_from_parsed(url) for url in urls], columns=list(FEATURE_COLUMNS))


def _pipeline(estimator: LogisticRegression | HistGradientBoostingClassifier) -> Pipeline:
    numeric = StandardScaler() if isinstance(estimator, LogisticRegression) else "passthrough"
    preprocess = ColumnTransformer(
        [
            ("numeric", numeric, list(NUMERIC_FEATURES)),
            (
                "tld",
                OneHotEncoder(
                    min_frequency=10,
                    max_categories=32,
                    handle_unknown="infrequent_if_exist",
                    sparse_output=False,
                    dtype=np.float32,
                ),
                ["tld"],
            ),
        ]
    )
    return Pipeline([("preprocess", preprocess), ("classifier", estimator)])


def candidates(seed: int) -> dict[str, Pipeline]:
    return {
        "logistic_regression": _pipeline(LogisticRegression(max_iter=500, random_state=seed)),
        "hist_gradient_boosting": _pipeline(
            HistGradientBoostingClassifier(
                max_iter=120,
                max_leaf_nodes=31,
                l2_regularization=1.0,
                early_stopping=False,
                random_state=seed,
            )
        ),
    }


def phishing_scores(pipeline: Pipeline, frame: pd.DataFrame) -> Scores:
    classes = list(pipeline.classes_)
    return np.asarray(pipeline.predict_proba(frame)[:, classes.index(1)], dtype=np.float64)


@dataclass(frozen=True, slots=True)
class ModelBundle:
    name: str
    feature_version: str
    pipeline: Pipeline

    def score(self, raw_url: str) -> float:
        if self.feature_version != FEATURE_VERSION:
            raise ValueError("Model and URL feature versions differ.")
        frame = feature_frame([parse_url(raw_url)])
        return float(phishing_scores(self.pipeline, frame)[0])


def load_model(path: Path) -> ModelBundle:
    """Load a model produced locally by PhishLens from a trusted source."""
    model = joblib.load(path)
    if not isinstance(model, ModelBundle) or model.feature_version != FEATURE_VERSION:
        raise ValueError("Artifact is not a compatible PhishLens model.")
    return model
