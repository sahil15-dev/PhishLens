# PhishLens

PhishLens is an offline URL phishing-risk research project for educational assessment. Phase 1 trains and compares models on domain-disjoint partitions. Phase 2 adds probability calibration, three risk levels, and per-prediction explanations from the fitted model.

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
