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

The later application roadmap uses a local FastAPI endpoint, a React dashboard with the PhishLens Prism visual design, and a Manifest V3 extension with user-initiated checks. These surfaces will share the offline inference path.
