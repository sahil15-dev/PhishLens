"""Phase 3 HTTP endpoints."""

import tomllib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Annotated, cast

from fastapi import APIRouter, Depends, Query, Request

from backend.email_api import EmailReport, EmailRequest, EmailResponse
from backend.errors import APIError
from backend.schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    ErrorResponse,
    HealthResponse,
    HistoryDeletion,
    HistoryPage,
    HistoryQuery,
    MetricsResponse,
)
from backend.service import Services

try:
    VERSION = version("phishlens")
except PackageNotFoundError:
    # The serving image runs the API sources without installing the training distribution.
    with (Path(__file__).resolve().parents[1] / "pyproject.toml").open("rb") as metadata:
        VERSION = str(tomllib.load(metadata)["project"]["version"])
router = APIRouter(
    responses={
        403: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)


def get_services(request: Request) -> Services:
    return cast(Services, request.app.state.services)


AppServices = Annotated[Services, Depends(get_services)]


@router.get("/health")
def health(services: AppServices) -> HealthResponse:
    model_ready = services.predictor is not None
    history_ready = services.history is not None
    metrics_ready = services.metrics is not None
    return HealthResponse(
        status="ok" if model_ready and history_ready and metrics_ready else "degraded",
        version=VERSION,
        model_ready=model_ready,
        email_model_ready=services.email.predictor is not None,
        history_ready=history_ready,
        metrics_ready=metrics_ready,
        model_version=services.predictor.model_version if services.predictor else None,
    )


@router.post(
    "/analyze/url",
    responses={code: {"model": ErrorResponse} for code in (400, 408, 413, 415, 422, 503)},
)
def analyze_url(body: AnalyzeRequest, services: AppServices) -> AnalyzeResponse:
    return services.analyze(body.url)


@router.get("/model/metrics", responses={503: {"model": ErrorResponse}})
def model_metrics(services: AppServices) -> MetricsResponse:
    if services.metrics is None:
        raise APIError(503, "metrics_unavailable", "Held-out metrics are unavailable.")
    return services.metrics


@router.post(
    "/analyze/email",
    responses={code: {"model": ErrorResponse} for code in (400, 408, 413, 415, 422, 503)},
)
def analyze_email(body: EmailRequest, services: AppServices) -> EmailResponse:
    return services.email.analyze(body)


@router.get("/model/metrics/email", responses={503: {"model": ErrorResponse}})
def email_metrics(services: AppServices) -> EmailReport:
    if services.email.metrics is None:
        raise APIError(503, "email_metrics_unavailable", "Saved email metrics are unavailable.")
    return services.email.metrics


@router.get("/history", responses={422: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})
def history(filters: Annotated[HistoryQuery, Query()], services: AppServices) -> HistoryPage:
    return services.require_history().page(filters)


@router.delete("/history", responses={503: {"model": ErrorResponse}})
def delete_history(services: AppServices) -> HistoryDeletion:
    return HistoryDeletion(deleted_count=services.require_history().clear())
