"""Text-only email service. This path has no history store."""

import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, NonNegativeInt, model_validator

from backend.errors import APIError
from backend.schemas import (
    FeatureContribution,
    OperatingPoint,
    Probability,
    ReliabilityEvaluation,
    RiskScore,
    RiskThresholds,
)
from ml.calibration import RiskLevel
from ml.email_model import MAX_BODY, MAX_SENDER, MAX_SUBJECT, EmailPredictor, load_email_model
from ml.inference import ModelArtifactError

logger = logging.getLogger(__name__)
_SENDER = re.compile(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+")


class EmailRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    subject: Annotated[str, Field(max_length=MAX_SUBJECT)] = ""
    sender: Annotated[str, Field(max_length=MAX_SENDER)] | None = None
    body: Annotated[str, Field(min_length=1, max_length=MAX_BODY)]

    @model_validator(mode="after")
    def validate_text(self) -> Self:
        if not self.body.strip() or (
            self.sender is not None and not _SENDER.fullmatch(self.sender)
        ):
            raise ValueError("The body or optional sender is invalid.")
        return self


class EmailResponse(BaseModel):
    risk_score: RiskScore
    risk_category: RiskLevel
    explanations: list[str]
    top_contributing_features: list[FeatureContribution]
    model_version: str
    timestamp: AwareDatetime


class EmailOperatingPoint(OperatingPoint):
    f1: Probability
    roc_auc: Probability
    confusion_matrix: tuple[
        tuple[NonNegativeInt, NonNegativeInt], tuple[NonNegativeInt, NonNegativeInt]
    ]


class EmailEvaluation(BaseModel):
    rows: NonNegativeInt
    phishing: NonNegativeInt
    likely_only: EmailOperatingPoint
    suspicious_or_likely: EmailOperatingPoint
    raw: ReliabilityEvaluation
    calibrated: ReliabilityEvaluation


class EmailReport(BaseModel):
    schema_version: Literal[1]
    model_version: str
    evaluated_at: AwareDatetime
    classifier: Literal["TF-IDF logistic regression"]
    order: Literal[1, 2]
    thresholds: RiskThresholds
    held_out: EmailEvaluation
    transfer: EmailEvaluation
    transfer_templates: NonNegativeInt


def _load_report(path: Path, predictor: EmailPredictor | None) -> EmailReport | None:
    try:
        maximum = 200_000
        with path.open("rb") as file:
            raw = file.read(maximum + 1)
        if len(raw) > maximum:
            raise ValueError("Email report exceeds its size limit.")
        report = EmailReport.model_validate_json(raw)
        if predictor is not None and (
            report.model_version != predictor.version
            or report.thresholds.warning != predictor.thresholds.warning
            or report.thresholds.likely != predictor.thresholds.likely
        ):
            raise ValueError("Email report refers to a different model.")
        return report
    except (OSError, ValueError):
        logger.warning("Email benchmark results are unavailable.")
        return None


@dataclass(slots=True)
class EmailService:
    predictor: EmailPredictor | None
    metrics: EmailReport | None

    @classmethod
    def start(cls, model_path: Path, metrics_path: Path) -> "EmailService":
        try:
            predictor = load_email_model(model_path)
        except ModelArtifactError:
            predictor = None
            logger.warning("Offline email inference is unavailable.")
        return cls(predictor, _load_report(metrics_path, predictor))

    def analyze(self, content: EmailRequest) -> EmailResponse:
        if self.predictor is None:
            raise APIError(
                503, "email_model_unavailable", "The offline email model is unavailable."
            )
        try:
            result = self.predictor.predict(content.subject, content.body)
        except ValueError:
            raise APIError(
                422, "invalid_email", "Enter text the email model can analyze."
            ) from None
        return EmailResponse(
            risk_score=100 * result.probability,
            risk_category=result.category,
            explanations=[reason.text for reason in result.reasons],
            top_contributing_features=[
                FeatureContribution(
                    feature=reason.feature,
                    direction=reason.direction,
                    log_odds=reason.log_odds,
                )
                for reason in result.reasons
            ],
            model_version=self.predictor.version,
            timestamp=datetime.now(UTC),
        )
