# PhishLens

PhishLens is an offline URL phishing-risk research project for educational assessment. Phase 1 trains and compares models on domain-disjoint partitions. Phase 2 adds probability calibration, three risk levels, and per-prediction explanations from the fitted model. Phase 3 serves those predictions through a loopback FastAPI API with private SQLite scan history and held-out metrics. Phase 4 adds the Prism web interface for scanning links, browsing history, and exploring measured model performance. Phase 5 adds experimental, text-only email analysis.

## Experimental email analysis

The email model scored **0.9994 F1** on the synthetic FERB holdout and **0.6451 F1** on a separate synthetic transfer benchmark. On the transfer benchmark, calibration worsened Brier score from **0.3542** to **0.4527**. Use this research prototype to inspect model behavior. Its scores and thresholds remain unvalidated for real inboxes.

In Prism, open **Scan ? Email** for text analysis and **Model Lab ? Email** for the recorded results. Email analysis is local and creates no history record. Use the saved email artifacts in `ml/artifacts/email/`. Check existing benchmark files offline with `.\.venv\Scripts\python.exe -m ml.train_email --check-data`. See the [email model card](docs/email-model.md) for dataset provenance, the interrupted DIFrauD acquisition, and reproduction commands.

## Run with Docker

From the repository root, run `docker compose up --build -d` and open [Prism](http://127.0.0.1:8080). The API listens on `http://127.0.0.1:8000`. Both published ports are bound to IPv4 loopback. Compose mounts saved model artifacts read-only and keeps SQLite history and its HMAC key in a named volume. See the [Docker guide](docs/docker.md) for first-time setup, extension integration, TLS-inspecting networks, and shutdown.

## Run locally

Use Python 3.12. From the repository root in Windows PowerShell, run the following commands.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[dev]'
.\.venv\Scripts\python.exe -m scripts.download_data
.\.venv\Scripts\python.exe -m ml.train
.\.venv\Scripts\python.exe -m ml.calibrate
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy
```

On Linux or macOS, use `python3.12 -m venv .venv` and replace `.\.venv\Scripts\python.exe` with `.venv/bin/python` throughout. The tests use a synthetic fixture and can run independently of the UCI download.

The dataset download is explicit. Training and scoring use URL strings offline. The CSV goes into `data/raw/` and training writes `metrics.json`, `split_manifest.json`, `evaluation.svg`, and `model.joblib` to `ml/artifacts/`. Both paths are ignored by Git. Reuse the downloaded CSV for subsequent runs and pass a fresh directory such as `--output ml/artifacts/run-2`. Load only locally generated, trusted model files.

Phase 2 adds JSON inference parameters, calibration metrics, and an SVG reliability plot under
`ml/artifacts/phase2/`. The calibration command uses the Phase 1 manifest and metrics. For a
subsequent run, pass a fresh `--output` directory. Use `--phase1` if the Phase 1 files are
outside the default directory.

## Start the local API

From the repository root with the project environment installed, run the following command.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

Open a second PowerShell window for a local health and analysis check.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/analyze/url -ContentType 'application/json' -Body '{"url":"https://example.com/"}'
```

Startup loads the Phase 2 URL inference JSON and saved metrics, plus the email JSON artifacts when available. Run the URL dataset and model commands above on a clean checkout if the URL artifacts are missing. The health endpoint
remains available in degraded mode when a capability is unavailable.

On first startup, Alembic initializes the SQLite database and the application creates a private
HMAC key file under `data/backend/`. Copy `.env.example` to `.env`
only if you want local overrides. Relative paths use the repository root. See the [API contract](docs/api.md)
and [security and privacy notes](docs/security.md).

## Start Prism

Run the local API in one terminal. Before starting it, explicitly allow the Vite origin.

```powershell
$env:PHISHLENS_CORS_ORIGINS='["http://127.0.0.1:5173"]'
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

In a second terminal at the repository root, install the locked Node dependencies and start Vite.

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev
```

Open [Prism](http://127.0.0.1:5173). See the [frontend guide](docs/frontend.md) for Node versions, environment settings, all screens, and development checks.

![Prism desktop scanner](docs/screenshots/prism-desktop.png)

[Mobile layout](docs/screenshots/prism-mobile.png) | [Real scan result](docs/screenshots/prism-analysis.png) | [Model Lab](docs/screenshots/prism-model-lab.png)

## Install the Chrome extension

PhishLens Prism can scan the active tab?s URL on demand in desktop Chrome. The extension uses the same local URL model as Prism. Follow the [build and installation guide](docs/extension.md) to load the unpacked package and authorize its exact Chrome origin.

## Offline inference

```python
from ml.inference import load_predictor

predictor = load_predictor()
result = predictor.predict("https://example.com/")
print(result.risk_level, result.risk_score, result.risk_decreasing)
```

## Measured baseline

Logistic regression was selected by validation F1. On the 49,828 held-out PhiUSIIL URLs, it reached precision 0.9897, recall 0.8574, F1 0.9188, and ROC-AUC 0.9851. It flagged 205 legitimate URLs and missed 3,261 phishing URLs. The split groups URLs by registrable domain.

See [dataset licensing and evaluation methods](docs/data.md), [architecture](docs/architecture.md), and the [implementation plan](docs/IMPLEMENTATION_PLAN.md).

## Measured calibration

Sigmoid calibration lowered held-out Brier score from **0.05219** to **0.04128**.
The risk cutoffs are **17.3** and **85.3** out of 100. Counting Suspicious as a warning
increased test recall to **97.07%** and increased the false-positive rate to **14.34%**.
See the [model card](docs/model-card.md) for the calibration comparison, validation trade-offs,
and examples.
