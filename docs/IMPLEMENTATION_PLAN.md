# Implementation plan

## Phase 0 · Foundation

- [x] Verify the local PhishLens Git root, branch, and origin.
- [x] Establish the Python project, PowerShell quickstart, monorepo directories, and local output exclusions.
- [x] Document the architecture, dataset provenance, and criteria for Phase 1.

## Phase 1 · URL models

- [x] Use the official UCI download under documented terms and verify source columns and the label mapping.
- [x] Audit malformed URLs, exact and normalized duplicates, and contradictory labels. Keep bulk data outside Git.
- [x] Share versioned offline features between training and inference, using a pinned public-suffix snapshot for domain grouping.
- [x] Produce reproducible, disjoint train, validation, and test partitions and record class counts.
- [x] Implement both classifiers, validation-only selection, one held-out test evaluation, and reproducible output artifacts.
- [x] Complete the offline test suite, lint, formatting, and strict type checks.
- [x] Run the official evaluation and record the measured results.

## Phase 2 · After review

Implement per-prediction contributions appropriate to the selected classifier, with tests for fidelity and feature-version compatibility. Use separate held-out calibration data to compare reliability and select risk thresholds without tuning on the Phase 1 test set.

## Later phases

Phase 3 adds the local FastAPI service. Phase 4 builds the Prism React dashboard. Phase 5 validates email as a separate capability. Phase 6 delivers and tests the Chrome extension and packaging.
