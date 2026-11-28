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

## Phase 2

- [x] Audit the committed baseline and reproduce its metrics and domain manifest from a clean snapshot.
- [x] Export versioned, JSON-only offline inference with exact signed logistic contributions and evidence-based reasons.
- [x] Fit calibrators, choose the method, and tune the cutoffs on separate validation groups.
- [x] Evaluate the locked model and thresholds on the held-out test. Document calibration and false-positive trade-offs in the [model card](model-card.md).
- [x] Verify offline inference, artifact handling, calibration, thresholds, and all Phase 1 regression checks.

## Phase 3 after approval

Integrate the offline predictor into a local FastAPI service. Define the URL analysis,
health, and model-metrics endpoints, and test input validation, artifact errors, and
the absence of network requests during prediction.

## Later phases

Phase 4 builds the Prism React dashboard. Phase 5 validates email as a separate capability.
Phase 6 delivers and tests the Chrome extension and packaging.
