"""Validated and documented API request and response contracts."""

from datetime import date
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, NonNegativeInt, model_validator

from ml.calibration import RiskLevel
from ml.features import MAX_URL_LENGTH

type Probability = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
type RiskScore = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
type Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
type CalibrationMethod = Literal["sigmoid", "isotonic"]
type CalibrationSeries = Literal["raw", "sigmoid", "isotonic"]


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    model_ready: bool
    email_model_ready: bool
    history_ready: bool
    metrics_ready: bool
    model_version: str | None


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    url: Annotated[str, Field(min_length=1, max_length=MAX_URL_LENGTH)]


class FeatureContribution(BaseModel):
    feature: str
    direction: Literal["increases_risk", "decreases_risk"]
    log_odds: float


class AnalyzeResponse(BaseModel):
    scan_id: UUID
    risk_score: RiskScore
    risk_category: RiskLevel
    explanations: list[str]
    top_contributing_features: list[FeatureContribution]
    model_version: str
    timestamp: AwareDatetime


class HistoryQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: Annotated[int, Field(ge=1, le=1_000_000)] = 1
    page_size: Annotated[int, Field(ge=1, le=100)] = 20
    risk_category: RiskLevel | None = None
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("The start date must precede or equal the end date.")
        return self


class HistoryEntry(BaseModel):
    scan_id: UUID
    url_id: Digest
    risk_score: RiskScore
    risk_category: RiskLevel
    model_version: str
    timestamp: AwareDatetime


class HistoryPage(BaseModel):
    items: list[HistoryEntry]
    page: int
    page_size: int
    total: NonNegativeInt


class HistoryDeletion(BaseModel):
    deleted_count: NonNegativeInt


class ClassCounts(BaseModel):
    legitimate: NonNegativeInt
    phishing: NonNegativeInt


class BinaryEvaluation(BaseModel):
    precision: Probability
    recall: Probability
    f1: Probability
    roc_auc: Probability | None
    confusion_matrix: tuple[
        tuple[NonNegativeInt, NonNegativeInt], tuple[NonNegativeInt, NonNegativeInt]
    ]
    class_counts: ClassCounts
    false_positives: NonNegativeInt
    false_negatives: NonNegativeInt


class RiskThresholds(BaseModel):
    warning: Probability
    likely: Probability

    @model_validator(mode="after")
    def validate_order(self) -> Self:
        if self.warning >= self.likely:
            raise ValueError("The warning threshold must precede the likely threshold.")
        return self


class ReliabilityBin(BaseModel):
    lower: Probability
    upper: Probability
    count: NonNegativeInt
    mean_probability: Probability | None
    observed_fraction: Probability | None


class ReliabilityEvaluation(BaseModel):
    brier: Probability
    bins: Annotated[list[ReliabilityBin], Field(min_length=10, max_length=10)]


class OperatingPoint(BaseModel):
    true_negatives: NonNegativeInt
    false_positives: NonNegativeInt
    false_negatives: NonNegativeInt
    true_positives: NonNegativeInt
    precision: Probability
    recall: Probability
    false_positive_rate: Probability


class CalibrationEvaluation(BaseModel):
    method: CalibrationMethod
    evaluated_at: AwareDatetime
    method_selection: dict[CalibrationSeries, ReliabilityEvaluation]
    held_out: dict[CalibrationSeries, ReliabilityEvaluation]
    operating_points: dict[Literal["suspicious_or_likely", "likely_only"], OperatingPoint]


class EvaluationMetadata(BaseModel):
    evaluated_at: AwareDatetime
    dataset_sha256: Digest
    classifier: str
    feature_version: str
    evaluation_split: Literal["held_out_test"] = "held_out_test"
    baseline_score_threshold: Probability
    baseline_threshold_rule: Literal["score > threshold"]
    test_rows: NonNegativeInt


class MetricsResponse(BinaryEvaluation):
    confusion_matrix_labels: tuple[Literal["legitimate"], Literal["phishing"]] = (
        "legitimate",
        "phishing",
    )
    model_version: str | None
    calibration: CalibrationEvaluation | None
    thresholds: RiskThresholds | None
    evaluation_metadata: EvaluationMetadata
