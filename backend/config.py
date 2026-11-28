"""Backend settings and the accepted loopback authorities."""

import re
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ml.email_model import EMAIL_MODEL_PATH, EMAIL_OUTPUT
from ml.inference import DEFAULT_BUNDLE

_LOOPBACK_AUTHORITY = re.compile(
    r"(?:localhost|127\.0\.0\.1|\[::1\])(?::([0-9]{1,5}))?", re.IGNORECASE | re.ASCII
)


_EXTENSION_ORIGIN = re.compile(r"chrome-extension://[a-p]{32}")


def is_loopback_authority(authority: str) -> bool:
    match = _LOOPBACK_AUTHORITY.fullmatch(authority)
    return match is not None and (match[1] is None or 1 <= int(match[1]) <= 65535)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PHISHLENS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    model_path: Path = DEFAULT_BUNDLE
    baseline_metrics_path: Path = DEFAULT_BUNDLE.parent.parent / "metrics.json"
    calibration_metrics_path: Path = DEFAULT_BUNDLE.parent / "calibration_metrics.json"
    email_model_path: Path = EMAIL_MODEL_PATH
    email_metrics_path: Path = EMAIL_OUTPUT / "metrics.json"
    db_path: Path = Path("data/backend/scan_history.sqlite3")
    hmac_key_path: Path = Path("data/backend/url-hmac.key")
    cors_origins: tuple[str, ...] = ()
    extension_origin: str | None = None
    max_body_bytes: Annotated[int, Field(ge=256, le=1_048_576)] = 65_536
    body_timeout_seconds: Annotated[float, Field(gt=0, le=60)] = 10.0
    rate_limit_requests: Annotated[int, Field(ge=1, le=10_000)] = 60
    rate_limit_seconds: Annotated[int, Field(ge=1, le=3600)] = 60

    @field_validator("cors_origins")
    @classmethod
    def validate_origins(cls, origins: tuple[str, ...]) -> tuple[str, ...]:
        for origin in origins:
            try:
                parsed = urlsplit(origin)
            except ValueError:
                raise ValueError("CORS requires exact HTTP(S) loopback origins.") from None
            if (
                parsed.scheme not in {"http", "https"}
                or not is_loopback_authority(parsed.netloc)
                or origin != f"{parsed.scheme}://{parsed.netloc}"
                or origin != origin.lower()
            ):
                raise ValueError("CORS requires exact HTTP(S) loopback origins.")
        return origins

    @field_validator("extension_origin")
    @classmethod
    def validate_extension_origin(cls, origin: str | None) -> str | None:
        if origin is not None and not _EXTENSION_ORIGIN.fullmatch(origin):
            raise ValueError(
                "Use an exact chrome-extension:// origin with a 32-character Chrome ID."
            )
        return origin
