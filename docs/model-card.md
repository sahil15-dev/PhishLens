# PhishLens URL model card

## Model and intended use

The Phase 2 model uses the PhiUSIIL logistic regression selected in Phase 1, with a sigmoid probability map. It supports offline educational assessment of HTTP(S) URL text. See the [dataset and license](data.md) for collection details, preprocessing, and attribution.

The calibration command refits the Phase 1 logistic pipeline on the original training partition. It checks the dataset SHA-256, reproduces the original domain manifest and validation metrics, and compares the exported log-odds with the fitted pipeline. Refitting enables a JSON-only inference artifact without opening the Phase 1 pickle.

## Evaluation protocol

A four-fold, stratified group split of the original validation partition uses seed `1729`. Two folds fit the calibration maps, one compares methods by Brier score, and one tunes the cutoffs. Run-time parameters were serialized and validated before the model scored the original held-out test URLs. The test set was previously reported for Phase 1 and remained outside Phase 2 fitting, method selection, and threshold tuning.

| Role | URLs | Domain groups | Phishing share |
| --- | ---: | ---: | ---: |
| Fit the classifier | 137,974 | 105,306 | 41.45% |
| Fit calibration | 24,295 | 16,122 | 49.10% |
| Select calibration method | 11,050 | 9,488 | 32.86% |
| Tune cutoffs | 11,754 | 9,495 | 37.83% |
| Held-out test | 49,828 | 35,096 | 45.88% |

The candidates fit on the same calibration data. Sigmoid fits a logistic map to the base log-odds. Isotonic fits a monotone piecewise-linear map. Brier score is the mean squared error of predicted probabilities against the binary label. Lower scores are better.

| Probability mapping | Method-selection Brier | Held-out Brier |
| --- | ---: | ---: |
| Raw logistic score | 0.01603 | 0.05219 |
| Sigmoid, selected calibrator | 0.03143 | 0.04128 |
| Isotonic | 0.03369 | — |

Raw scores had the lowest Brier score on the method-selection subset. Sigmoid ranked first among the two fitted calibrators and reduced Brier score by 20.9% relative to raw scores on the held-out test. The fit, selection, and test subsets have different class balances. This run provides evidence within PhiUSIIL and leaves cross-source calibration unmeasured.

The generated `ml/artifacts/phase2/reliability.svg` compares the method-selection and held-out reliability curves. Each point plots mean score against observed phishing fraction in one of ten equal-width bins. Point size reflects bin support. Exact bin counts and scores are in `calibration_metrics.json`.

## Risk thresholds and trade-offs

The score is calibrated probability multiplied by 100. **Low Risk** is below **17.3**, **Suspicious** is **17.3** to below **85.3**, and **Likely Phishing** is **85.3** or above. Comparisons use unrounded probabilities. Probability is a model estimate for this dataset, the category is a policy for how to act on that estimate, and certainty about the individual URL is unknown.

Thresholds were selected on a 0.001 probability grid. The warning cutoff minimizes validation false positives subject to at least 97% recall, with the highest threshold breaking ties. The 10% false-positive target was infeasible at that recall on the grid. The policy retained the recall target and reached a validation false-positive rate of 13.81%. The high cutoff maximizes recall above the warning cutoff while maintaining at least 98% precision on validation.

| Policy | Validation precision | Validation recall | Validation FPR | Test precision | Test recall | Test FPR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Phase 1 raw score > 0.50 | 98.64% | 84.59% | 0.71% | 98.97% | 85.74% | 0.76% |
| Likely Phishing only | 98.01% | 86.44% | 1.07% | 98.42% | 88.03% | 1.20% |
| Suspicious or Likely Phishing | 81.04% | 97.03% | 13.81% | 85.16% | 97.07% | 14.34% |

The warning cutoff caught 2,591 more test phishing URLs than the Phase 1 cutoff. It flagged 3,866 legitimate URLs and missed 670 phishing URLs. The high cutoff flagged 323 legitimate URLs and missed 2,737 phishing URLs. A lower phishing base rate can reduce precision at the same recall and false-positive rate.

## Explanations

Each numeric feature contributes its fitted logistic coefficient multiplied by its standardized value. The suffix contributes the weight of the active one-hot indicator, with the fitted rare/unseen fallback. The intercept plus all signed contributions reconstructs the pre-calibration log-odds. The reference is the training mean for numeric features and an inactive indicator for the suffix. The API returns up to three positive and three negative reasons with measured evidence. The probability uses a nonlinear map, so the terms are in log-odds units. They describe associations learned by this model.

Measured offline examples from the generated artifact follow. The example addresses illustrate model behavior.

| Input | Score | Category | Evidence from the model |
| --- | ---: | --- | --- |
| `https://example.com/` | 4.25 | Low Risk | HTTPS pushed away from phishing (−3.803). Two hostname labels pushed toward phishing (+3.639). |
| `https://example.net/` | 19.10 | Suspicious | Two hostname labels pushed toward phishing (+3.639). HTTPS pushed away from phishing (−3.803). |
| `https://example.org/account` | 99.96 | Likely Phishing | One path segment pushed toward phishing (+6.015). The `.org` suffix pushed away from phishing (−3.866). |

All 3,130 phishing URLs that the Phase 1 cutoff missed on the original validation partition used HTTPS and had a root path without a query. The caught phishing URLs had those properties at rates of 42.76% and 71.56%, respectively. These are validation aggregates. The strong weight on path depth and the example predictions show how this dataset can reward patterns that also occur in ordinary URLs. The model has only lexical evidence, and this release does not measure transfer to new time periods or independent collection sources.

## Reproduction and integration

From the repository root, run `python -m ml.train` to create the Phase 1 manifest and metrics, then `python -m ml.calibrate` to generate the Phase 2 artifact, metrics, and plot. Use the same venv and original dataset CSV. The [README](../README.md) includes the PowerShell commands. The inference loader accepts only the versioned JSON schema and derives the model version from the bundle bytes. The Python API exposes the calibrated probability, tier, version, log-odds, and reasons. Invalid input raises `InvalidURL`. Unavailable or incompatible artifacts raise `ModelArtifactError`.
