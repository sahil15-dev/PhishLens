# Proposed PhishLens v1.0 release notes

This is the proposed first portfolio release of PhishLens, a local research tool for understanding phishing-risk estimates.

- Prism analyzes HTTP and HTTPS URL text and explains the calibrated score through signed model contributions. It includes private URL history, light and dark themes, and Model Lab for recorded evaluation results.
- Experimental email analysis scores English subject and body text locally. Email scans create no history records.
- The unpacked Chrome extension analyzes the active tab on demand through the same local URL API.
- Docker Compose runs FastAPI and the production Prism build with loopback-only published ports. SQLite history and its HMAC key persist together in a named volume.

## Measured results and limits

The domain-disjoint PhiUSIIL holdout contained 49,828 URLs. The raw logistic baseline had 0.9188 F1 and 0.9851 ROC-AUC. Sigmoid calibration reduced held-out Brier score from 0.05219 to 0.04128. At the warning cutoff, recall was 97.07% with a 14.34% false-positive rate. The model evaluates URL syntax. It can miss phishing, including at Low Risk, and has no independent cross-source or time-forward evaluation. [URL model card](model-card.md)

The email model achieved 0.9994 F1 on the FERB synthetic holdout and 0.6451 F1 on a separate synthetic transfer benchmark. Transfer Brier increased from 0.3542 to 0.4527 after calibration. Use the model for research into text signals. Its reliability in real inboxes is unknown. [Email model card](email-model.md)

A source checkout can start and run its tests without datasets. Scoring and Model Lab need compatible, trusted local JSON artifacts. The setup guide documents how to reproduce them from the attributed source datasets. The API is intended for a single user on loopback. Desktop Chrome runs the extension as an unpacked add-on. [Setup instructions](../README.md#clean-checkout-setup)

The [demo](screenshots/prism-demo.gif) uses frames captured from a real local Chrome session. It submits the text `https://example.net/` to the saved URL model, shows the result and explanations, and opens Model Lab.

## Publication decisions

Select a source-code license before describing the project as open source. MIT is a permissive option if the copyright holder wants to permit reuse. The dataset and font notices continue to apply to those materials. The repository currently has no top-level source license.

Approve the first push separately. Before tagging or publishing v1.0, decide whether to align the existing `0.1.0` package and extension versions with that tag. Preserve the approved data and artifact distribution boundaries.
