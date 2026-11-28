"""Offline text features and data-only email inference."""

import hashlib
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from html.parser import HTMLParser
from itertools import pairwise
from pathlib import Path
from types import MappingProxyType
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ml.calibration import RiskLevel, RiskThresholds, SigmoidCalibration
from ml.explanations import Reason
from ml.inference import ModelArtifactError

EMAIL_FEATURE_VERSION = "email-tfidf-v1"
EMAIL_OUTPUT = Path("ml/artifacts/email")
EMAIL_MODEL_PATH = EMAIL_OUTPUT / "inference.json"
MAX_SUBJECT = 300
MAX_BODY = 12_000
MAX_SENDER = 320
_MAX_ARTIFACT = 4_000_000
_LINK = re.compile(r"https?://[^\s<>]+|(?<!\w)www\.[^\s<>]+|\[url\]", re.I)
_ADDRESS = re.compile(r"[\w.+-]+@[\w.-]+\.[^\W\d_]{2,}|\[email_address\]", re.I)
_PHONE_FILE = re.compile(r"\[(?:phone_number|file)\]", re.I)
_WORD = re.compile(r"[a-z]{2,35}", re.ASCII)
_TERM = re.compile(r"[a-z]{2,35}(?: [a-z]{2,35})?")
_REPLY = re.compile(r"^\s*(?:(?:re|fw|fwd):\s*)+", re.I)
_HTML = re.compile(r"</?[a-z][^<>]{0,150}>", re.I)

_SIGNALS = (
    (
        "credential_wording",
        "Credential-related wording",
        frozenset(
            {"login", "password", "credentials", "credential", "verification", "verify", "signin"}
        ),
    ),
    (
        "payment_wording",
        "Payment or transfer wording",
        frozenset({"payment", "bank", "invoice", "transfer", "wire", "refund", "billing"}),
    ),
    (
        "time_pressure_wording",
        "Time-pressure wording",
        frozenset({"urgent", "immediately", "deadline", "suspended", "expire", "asap", "expires"}),
    ),
    ("link_reference", "Link references", frozenset({"urlmarker", "link", "click"})),
)


class _VisibleText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skipped: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "head", "title", "template"}:
            self.skipped = self.skipped or tag
        elif not self.skipped:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if self.skipped == tag:
            self.skipped = None
        if not self.skipped:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self.skipped:
            self.parts.append(data)


def normalize(text: str) -> str:
    value = unicodedata.normalize("NFKC", text)
    if _HTML.search(value):
        parser = _VisibleText()
        try:
            parser.feed(value)
            parser.close()
            value = "".join(parser.parts)
        except (AssertionError, ValueError):
            value = _HTML.sub(" ", value)
    value = _LINK.sub(" urlmarker ", value)
    value = _ADDRESS.sub(" addressmarker ", value)
    value = _PHONE_FILE.sub(" ", value)
    return " ".join(_WORD.findall(value.casefold()))


def subject_text(subject: str) -> str:
    return normalize(_REPLY.sub("", subject[:MAX_SUBJECT]))


def prepare_email(subject: str, body: str) -> str:
    return " ".join(part for part in (subject_text(subject), normalize(body[:MAX_BODY])) if part)


Finite = Annotated[float, Field(allow_inf_nan=False)]


class EmailArtifact(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    schema_version: Literal[1] = 1
    feature_version: Literal["email-tfidf-v1"] = "email-tfidf-v1"
    order: Literal[1, 2]
    intercept: Finite
    # Values are IDF and classifier coefficient in vectorizer order.
    terms: Annotated[
        dict[str, Annotated[list[Finite], Field(min_length=2, max_length=2)]],
        Field(min_length=1, max_length=12_000),
    ]
    slope: Finite
    offset: Finite
    warning: Finite
    likely: Finite


@dataclass(frozen=True, slots=True)
class EmailPrediction:
    probability: float
    category: RiskLevel
    reasons: tuple[Reason, ...]


@dataclass(frozen=True, slots=True)
class EmailPredictor:
    version: str
    order: Literal[1, 2]
    intercept: float
    terms: MappingProxyType[str, tuple[float, float]]
    calibration: SigmoidCalibration
    thresholds: RiskThresholds

    def contributions(self, normalized: str) -> dict[str, float]:
        tokens = normalized.split()
        counts = Counter(tokens)
        if self.order == 2:
            counts.update(f"{left} {right}" for left, right in pairwise(tokens))
        features = {
            term: ((1 + math.log(count)) * weight[0], weight[1])
            for term, count in counts.items()
            if (weight := self.terms.get(term)) is not None
        }
        norm = math.sqrt(math.fsum(tf * tf for tf, _ in features.values())) or 1.0
        return {term: tf / norm * coefficient for term, (tf, coefficient) in features.items()}

    def predict(self, subject: str, body: str) -> EmailPrediction:
        contributions = self.contributions(prepare_email(subject, body))
        if not contributions:
            raise ValueError("The email contains no words recognized by the model.")
        probability = self.calibration.probability(
            self.intercept + math.fsum(contributions.values())
        )
        groups: dict[tuple[str, str], list[float]] = {}
        for term, value in contributions.items():
            tokens = set(term.split())
            group = next(
                ((key, title) for key, title, words in _SIGNALS if tokens & words),
                ("other_wording", "Other word patterns"),
            )
            groups.setdefault(group, []).append(value)
        reasons = []
        for (key, title), values in sorted(
            groups.items(), key=lambda item: -abs(math.fsum(item[1]))
        ):
            amount = math.fsum(values)
            if abs(amount) <= 1e-8:
                continue
            direction: Literal["increases_risk", "decreases_risk"] = (
                "increases_risk" if amount > 0 else "decreases_risk"
            )
            verb = "raised" if amount > 0 else "lowered"
            reasons.append(Reason(key, direction, amount, f"{title} {verb} the model's score."))
        return EmailPrediction(probability, self.thresholds.classify(probability), tuple(reasons))


def load_email_model(path: Path) -> EmailPredictor:
    try:
        with path.open("rb") as source:
            raw = source.read(_MAX_ARTIFACT + 1)
        if len(raw) > _MAX_ARTIFACT:
            raise ValueError("Email artifact exceeds its size limit.")
        artifact = EmailArtifact.model_validate_json(raw)
        terms = {}
        for term, (idf, coefficient) in artifact.terms.items():
            if not _TERM.fullmatch(term) or not 1 <= idf <= 100 or abs(coefficient) > 1000:
                raise ValueError("Invalid email vocabulary.")
            terms[term] = (idf, coefficient)
        if max(abs(artifact.intercept), abs(artifact.slope), abs(artifact.offset)) > 1000:
            raise ValueError("Invalid email parameters.")
        return EmailPredictor(
            "email-" + hashlib.sha256(raw).hexdigest()[:16],
            artifact.order,
            artifact.intercept,
            MappingProxyType(terms),
            SigmoidCalibration(artifact.slope, artifact.offset),
            RiskThresholds(artifact.warning, artifact.likely),
        )
    except (OSError, ValueError, RecursionError):
        raise ModelArtifactError("The offline email model is missing or incompatible.") from None
