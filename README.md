# PhishLens

PhishLens is an offline URL phishing-risk research project. The Phase 1 Python pipeline learns from labeled URLs and compares models on domain-disjoint partitions. Its scores are uncalibrated model outputs and are intended for educational risk assessment.

## Run locally

Use Python 3.12. From the repository root in Windows PowerShell, run the following commands.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[dev]'
.\.venv\Scripts\python.exe -m scripts.download_data
.\.venv\Scripts\python.exe -m ml.train
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy
```

On Linux or macOS, use `python3.12 -m venv .venv` and replace `.\.venv\Scripts\python.exe` with `.venv/bin/python` throughout. The tests use a synthetic fixture and can run independently of the UCI download.

The dataset download is explicit. Training and scoring use URL strings offline. The CSV goes into `data/raw/` and training writes `metrics.json`, `split_manifest.json`, `evaluation.svg`, and `model.joblib` to `ml/artifacts/`. Both paths are ignored by Git. Reuse the downloaded CSV for subsequent runs and pass a fresh directory such as `--output ml/artifacts/run-2`. Load only locally generated, trusted model files.

## Measured baseline

Logistic regression was selected by validation F1. On the 49,828 held-out PhiUSIIL URLs, it reached precision 0.9897, recall 0.8574, F1 0.9188, and ROC-AUC 0.9851. It flagged 205 legitimate URLs and missed 3,261 phishing URLs. The split groups URLs by registrable domain.

See [dataset licensing and evaluation methods](docs/data.md), [architecture](docs/architecture.md), and the [implementation plan](docs/IMPLEMENTATION_PLAN.md).
