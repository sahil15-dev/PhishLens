# PhishLens

PhishLens is a local, explainable phishing-risk research tool. Its Prism dashboard and Chrome extension use the same offline URL model. Prism also offers experimental analysis of English email text and a Model Lab with the recorded evaluations.

![PhishLens Prism dashboard running locally in Chrome](docs/screenshots/prism-desktop.png)

[URL scan demo](docs/screenshots/prism-demo.gif) · [Scan result](docs/screenshots/prism-analysis.png) · [Model Lab](docs/screenshots/prism-model-lab.png) · [Mobile](docs/screenshots/prism-mobile.png) · [Dark mode](docs/screenshots/prism-dark.png)

## What it does

- **URL scoring** uses lexical features, sigmoid calibration, and signed contributions from logistic regression. It reports Low Risk, Suspicious, or Likely Phishing and explains which signals moved the score.
- **Experimental email scoring** uses TF-IDF and logistic regression on the subject and body. It excludes the sender from scoring and does not assess sender authentication, attachments, or link destinations.
- **Prism** provides a scanner, URL history, and Model Lab with held-out metrics and calibration plots. The Chrome Manifest V3 extension scans the active tab after you select **Analyze tab**.

## Architecture

```mermaid
flowchart LR
    Prism["Prism dashboard"] --> API["Loopback FastAPI"]
    Chrome["Chrome toolbar"] -->|Explicit URL scan| API
    API --> URL["Offline URL predictor"]
    API --> Email["Offline email predictor"]
    Artifacts["Trusted local JSON"] --> URL & Email
    Artifacts -->|Saved reports| API
    API -->|URL metadata and HMAC identifier| History["Local SQLite"]
```

Python 3.12, scikit-learn, and pandas support training. FastAPI, Pydantic, Alembic, and SQLite back the local API. The dashboard uses React, TypeScript, Vite, and Visx. Docker Compose runs a slim Python backend and a non-root Nginx container serving the production web build. [Architecture details](docs/architecture.md)

## Measured results

| Evaluation | Samples | Measured result |
| --- | ---: | --- |
| PhiUSIIL URL holdout, logistic regression baseline | 49,828 | Precision **0.9897**, recall **0.8574**, F1 **0.9188**, ROC-AUC **0.9851** |
| PhiUSIIL URL holdout, sigmoid calibration | 49,828 | Brier score **0.05219 raw → 0.04128 calibrated** |
| FERB synthetic email holdout | 2,980 | **0.9994 F1**, Brier **0.0018 raw → 0.0007 calibrated** |
| Separate synthetic email transfer benchmark | 1,900 | **0.6451 F1**, Brier **0.3542 raw → 0.4527 calibrated** |

The URL holdout is split by registrable domain within PhiUSIIL. At the calibrated warning cutoff of **17.3/100**, counting Suspicious and Likely Phishing together caught **97.07%** of phishing URLs and flagged **14.34%** of legitimate URLs. The Likely Phishing cutoff is **85.3/100**. These measurements describe one collection and leave cross-source and future-campaign performance unknown. A Low Risk result is a model estimate and can miss phishing. [URL model card](docs/model-card.md)

The email model remains a research prototype. Its lower transfer F1 and worse calibrated Brier score on the second synthetic benchmark limit what the score can tell you about real inboxes. [Email model card](docs/email-model.md)

## Clean-checkout setup

A source checkout can build and start the services and run the tests. Predictions and evaluation reports require trusted local JSON files under `ml/artifacts/`. Without them, health reports degraded readiness and the corresponding API routes return `503`. Docker mounts the files read-only. The source repository and images omit datasets and model artifacts. [Required artifact paths](docs/docker.md#supply-trusted-model-artifacts)

### Set up the Python environment

Run the following from the repository root in PowerShell. Use Python 3.12. On Linux or macOS, use `python3.12 -m venv .venv` and replace `.\.venv\Scripts\python.exe` with `.venv/bin/python`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip==26.2.0
.\.venv\Scripts\python.exe -m pip install -e '.[dev]'
```

### Prepare the models

Use an existing trusted artifact set or generate one locally before enabling scans. These commands are the explicit first-time data acquisition and offline training workflow. The inputs are CC BY 4.0, and their sources and attribution are recorded in the dataset documentation.

```powershell
.\.venv\Scripts\python.exe -m scripts.download_data
.\.venv\Scripts\python.exe -m ml.train
.\.venv\Scripts\python.exe -m ml.calibrate
```

The URL pipeline downloads the official PhiUSIIL CSV, writes the split manifest and baseline report, then checks that manifest when exporting the calibrated JSON and reliability report. For a repeat run, use fresh output directories and pass the Phase 1 path to `ml.calibrate --phase1`. [URL data and license](docs/data.md)

The optional email workflow uses the two pinned Zenodo releases described in the [email model card](docs/email-model.md). Check the input files before training. DIFrauD is excluded.

```powershell
.\.venv\Scripts\python.exe -m scripts.download_email_data
.\.venv\Scripts\python.exe -m ml.train_email --check-data
.\.venv\Scripts\python.exe -m ml.train_email
```

### Start with Docker Compose

Use Docker Engine 28 or later with Linux containers and Compose v2.20 or later. The build fetches base images and dependencies. Use the model setup above for working predictions.

```powershell
docker compose up --build -d
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/health
```

Open [Prism on port 8080](http://127.0.0.1:8080). Both ports are published on IPv4 loopback. `docker compose down` stops the stack and preserves its SQLite history and HMAC key. [Docker setup and troubleshooting](docs/docker.md)

### Run locally

Set the dashboard origin and start the API in one terminal.

```powershell
$env:PHISHLENS_CORS_ORIGINS='["http://127.0.0.1:5173"]'
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

Use a second terminal from the repository root. See the frontend guide for supported Node.js versions.

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev
```

Open [Prism on port 5173](http://127.0.0.1:5173). The API creates the SQLite database and its HMAC key under `data/backend/`. Copy `.env.example` to `.env` for local overrides. [Frontend setup](docs/frontend.md) · [HTTP API](docs/api.md)

### Install the Chrome extension

1. With the frontend dependencies installed, run `npm.cmd --prefix extension run build`.
2. In desktop Chrome, enable **Developer mode** at `chrome://extensions`, then choose **Load unpacked** and select `extension/dist`.
3. Set `$env:PHISHLENS_EXTENSION_ORIGIN='chrome-extension://<extension-id>'` using the copied extension ID. Start the native API in the same shell or run `docker compose up -d` to apply it to the Docker stack.
4. Open the Prism toolbar popup on an HTTP(S) tab and select **Analyze tab**.

[Extension setup and troubleshooting](docs/extension.md)

## Privacy and security

The API scores text locally without fetching submitted sites or resolving their hostnames. Email text and results are excluded from history and application logs. SQLite keeps URL scan metadata and a keyed identifier. The extension uses `activeTab` and its local host permission, with its content security policy limiting API requests to port 8000. The API checks loopback access and requires exact allowed browser origins. Other local processes can reach the API, so keep it on loopback. [Security and privacy details](docs/security.md)

## Tests

The test suites use fixtures and run without external datasets or trained artifacts. GitHub Actions runs the checks on pushes to `main` and pull requests targeting it. For local verification, install the dependencies as described above. [CI workflow](.github/workflows/ci.yml)

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pip check
npm.cmd --prefix frontend test
npm.cmd --prefix extension test
foreach ($package in 'frontend','extension') {
    foreach ($check in 'lint','format:check','typecheck','build') {
        npm.cmd --prefix $package run $check
        if ($LASTEXITCODE -ne 0) { throw "$package $check failed" }
    }
}
docker compose config --quiet
```

## Project structure

| Path | Contents |
| --- | --- |
| `ml/`, `scripts/` | Offline predictors, training, evaluation, and explicit dataset acquisition |
| `backend/` | FastAPI request boundary, artifact loading, and SQLite migrations |
| `frontend/`, `extension/` | Prism dashboard and unpacked Chrome extension |
| `docker/`, `compose.yaml` | Local container builds and service configuration |
| `tests/`, `docs/` | Python regression tests, model cards, and operational documentation |
| `showcase/` | Static portfolio site with a recorded demo and [local preview instructions](showcase/README.md) |

## Future evaluation

Evaluate the URL model on independently collected, newer URLs and report calibration and threshold trade-offs across sources. Evaluate the email model on consented, anonymized real-world email with campaign and near-duplicate separation. A future artifact distribution plan should cover provenance, licensing, checksums, and matching evaluation reports.
