# Architecture

Phase 1 implements a local Python pipeline. Its network boundary is the explicit dataset downloader.

```mermaid
flowchart LR
    UCI["UCI PhiUSIIL archive"] -->|Explicit HTTPS download| CSV["Ignored local CSV"]
    CSV --> Ingest["Validate URL and label, invert label, audit duplicates"]
    Ingest --> Split["Assign disjoint registered-domain groups"]
    Split --> Train["Fit preprocessing and both classifiers on training URLs"]
    Split --> Valid["Validation URLs and labels"]
    Train --> Select["Select by phishing-class validation F1"]
    Valid --> Select
    Split --> Test["Held-out URLs and labels"]
    Select --> Measure["Evaluate selected classifier"]
    Test --> Measure
    Measure --> Export["Metrics, chart, group manifest, local model"]
    Raw["URL string"] --> Features["Shared offline lexical feature extractor"]
    Train -. uses .-> Features
    Measure -. uses .-> Features
    Features --> Score["Offline score"]
    Export --> Score
```

`ml/features.py` owns normalization, URL parsing, public-suffix grouping, and the feature schema. `ml/data.py` maps labels and audits exclusions. `ml/split.py` assigns and checks the partitions. `ml/model.py` builds the pipelines and provides offline scoring. `ml/train.py` fits, selects, and publishes the evaluation artifacts.

## Phase 2 offline inference

```mermaid
flowchart LR
    Tr["Original training groups"] --> Linear["Refit selected logistic model"]
    V["Original validation groups"] --> Fit["Calibration fit"]
    V --> Compare["Choose method by Brier score"]
    V --> Tune["Tune both risk cutoffs"]
    Linear --> Fit
    Fit --> Compare
    Compare --> Tune
    Tune --> Bundle["Versioned JSON bundle"]
    Linear --> Bundle
    Bundle --> E["Evaluate locked choices on the original test groups"]
    Bundle --> Predictor["Offline predictor"]
    Raw["HTTP or HTTPS URL text"] --> Lex["Shared lexical extractor"]
    Lex --> Predictor
    Predictor --> Result["Calibrated score, risk category, signed reasons"]
```

The validation roles are domain-disjoint and the bundle is locked before test scoring.
`ml/inference.py` validates data-only JSON, computes log-odds from fitted
preprocessing and coefficients, and applies the frozen probability map and thresholds.
Its structured output supports a future FastAPI adapter, and inference runs without DNS or HTTP requests.

## Phase 3 local backend

```mermaid
flowchart LR
    Browser["Local client"] --> Guard["Loopback and origin checks"]
    Guard --> Policy["Rate limit and JSON body limit"]
    Policy --> API["FastAPI routes and Pydantic contracts"]
    JSON["Phase 2 inference JSON"] --> Predictor["Offline URL predictor"]
    API --> Predictor
    API --> Metrics["Validated held-out metrics"]
    History["SQLite scan metadata"] <--> API
    Key["Private local HMAC key"] --> History
    Alembic["Alembic schema revisions"] --> History
```

The application loads the predictor and metrics at startup. Inference, history, and
metrics have separate readiness flags. A successful scan stores metadata and a keyed
fingerprint in a SQLite transaction. History queries never return the predictor's
feature values or explanations.

The next application phase adds the PhishLens Prism React dashboard against the
[HTTP API](api.md).
