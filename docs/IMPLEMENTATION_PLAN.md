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

## Phase 3

- [x] Serve the existing offline predictor through the local FastAPI URL analysis endpoint.
- [x] Expose health and held-out metrics with explicit readiness and error responses.
- [x] Add Alembic-managed SQLite history, HMAC identifiers, filters, pagination, and deletion.
- [x] Enforce loopback access, origin restrictions, body limits, local rate limiting, and redacted errors.
- [x] Verify the backend and existing ML regression suite. Document the API and privacy boundaries.

## Phase 4

- [x] Deliver the responsive Prism visual system, navigation, and light and dark themes.
- [x] Use the live local API for scans, private history, and measured Model Lab output.
- [x] Explain the offline feature and calibration sequence, privacy model, and evaluation limits.
- [x] Verify frontend behavior, browser layouts, and backend regressions.

## Phase 5 ? Experimental email analysis

- [x] Add independent text-only email inference and explanations.
- [x] Integrate email scanning and recorded benchmarks in Prism while preserving URL scanning.
- [x] Verify the local FERB artifact and privacy behavior. Record the provenance, transfer results, and calibration limitations in the [email model card](email-model.md).
- [ ] Evaluate against verified, representative real-world email before relying on the model in production.

## Phase 6 ? Chrome extension

- [x] Build the unpacked Manifest V3 package with a Prism popup.
- [x] Read the active tab only on explicit action and score locally using the existing URL endpoint.
- [x] Verify permissions, response handling, accessibility states, and offline behavior. Document [installation and verification](extension.md).

## Later phases

The local [Docker Compose deployment](docker.md) packages the backend and dashboard. Final v1.0 verification and publication are separate milestones.
