FROM python:3.12-slim-bookworm

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PHISHLENS_DB_PATH=/var/lib/phishlens/scan_history.sqlite3 \
    PHISHLENS_HMAC_KEY_PATH=/var/lib/phishlens/url-hmac.key

COPY pyproject.toml ./
# Use the project's pins for the JSON inference service. Training runs on the host.
RUN --mount=type=secret,id=build_ca python - <<'PY'
import os
import subprocess
import sys
import tomllib
from pathlib import Path

runtime = {"alembic", "fastapi", "idna", "pydantic", "pydantic-settings",
           "sqlalchemy", "starlette", "tldextract", "uvicorn"}
project = tomllib.loads(Path("pyproject.toml").read_text())["project"]
pins = {spec.split("==")[0]: spec for spec in project["dependencies"]}
if Path("/run/secrets/build_ca").is_file():
    os.environ["PIP_CERT"] = "/run/secrets/build_ca"
subprocess.run([sys.executable, "-m", "pip", "install", "--no-cache-dir", "pip==26.2.0"],
               check=True)
subprocess.run([sys.executable, "-m", "pip", "install", "--no-cache-dir",
                *(pins[name] for name in sorted(runtime))], check=True)
PY

RUN groupadd --gid 10001 phishlens \
    && useradd --uid 10001 --gid phishlens --no-create-home phishlens \
    && install -d -m 0700 -o phishlens -g phishlens /var/lib/phishlens
COPY backend/ ./backend/
COPY ml/__init__.py ml/calibration.py ml/email_model.py ml/explanations.py ml/features.py ml/inference.py ./ml/
USER 10001:10001
EXPOSE 8001
HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/health', timeout=2).close()"]
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8001", "--no-proxy-headers", "--no-access-log"]
