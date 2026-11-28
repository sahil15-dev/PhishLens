"""Connect the frozen offline predictor to local scan history."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from alembic.util import CommandError
from sqlalchemy.exc import SQLAlchemyError

from backend.artifacts import load_metrics
from backend.config import Settings
from backend.email_api import EmailService
from backend.errors import APIError
from backend.history import HistoryStore, fingerprint, load_hmac_key
from backend.schemas import AnalyzeResponse, FeatureContribution, HistoryEntry, MetricsResponse
from ml.features import InvalidURL, parse_url
from ml.inference import ModelArtifactError, URLPredictor, load_predictor

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class Services:
    predictor: URLPredictor | None
    history: HistoryStore | None
    metrics: MetricsResponse | None
    key: bytes | None
    email: EmailService

    @classmethod
    def start(cls, settings: Settings) -> "Services":
        predictor = None
        try:
            predictor = load_predictor(settings.model_path)
        except ModelArtifactError:
            logger.warning("Offline inference is unavailable.")
        metrics = load_metrics(settings, predictor)
        history = None
        key = None
        try:
            key = load_hmac_key(settings.hmac_key_path)
            history = HistoryStore(settings.db_path)
        except (OSError, ValueError, SQLAlchemyError, CommandError):
            logger.warning("Local scan history is unavailable.")
        email = EmailService.start(settings.email_model_path, settings.email_metrics_path)
        return cls(predictor, history, metrics, key, email)

    def close(self) -> None:
        if self.history is not None:
            self.history.close()

    def require_history(self) -> HistoryStore:
        if self.history is None:
            raise APIError(503, "history_unavailable", "Local scan history is unavailable.")
        return self.history

    def analyze(self, url: str) -> AnalyzeResponse:
        if self.predictor is None:
            raise APIError(503, "model_unavailable", "The offline model is unavailable.")
        history = self.require_history()
        if self.key is None:
            raise APIError(503, "history_unavailable", "Local scan history is unavailable.")
        try:
            url_id = fingerprint(parse_url(url).normalized, self.key)
            prediction = self.predictor.predict(url)
        except (InvalidURL, UnicodeError):
            raise APIError(422, "invalid_url", "Provide a valid absolute HTTP(S) URL.") from None

        scan = HistoryEntry(
            scan_id=uuid4(),
            url_id=url_id,
            risk_score=prediction.risk_score,
            risk_category=prediction.risk_level,
            model_version=prediction.model_version,
            timestamp=datetime.now(UTC),
        )
        reasons = sorted(
            (*prediction.risk_increasing, *prediction.risk_decreasing),
            key=lambda reason: (-abs(reason.log_odds), reason.feature),
        )
        result = AnalyzeResponse(
            scan_id=scan.scan_id,
            risk_score=scan.risk_score,
            risk_category=scan.risk_category,
            model_version=scan.model_version,
            timestamp=scan.timestamp,
            explanations=[reason.text for reason in reasons],
            top_contributing_features=[
                FeatureContribution(
                    feature=reason.feature,
                    direction=reason.direction,
                    log_odds=reason.log_odds,
                )
                for reason in reasons
            ],
        )
        history.add(scan)
        return result
