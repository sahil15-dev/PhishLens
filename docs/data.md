# Dataset and evaluation

The primary dataset is PhiUSIIL Phishing URL (Website), UCI Machine Learning Repository dataset 967, by Arvind Prasad and Shalini Chandra (2024). The dataset is licensed under CC BY 4.0, which permits reuse and adaptation with attribution and disclosure of changes. PhishLens changes the label convention, filters and deduplicates rows, and computes its own features. [UCI dataset and citation](https://archive.ics.uci.edu/dataset/967/phiusiil+phishing+url+dataset) · [CC BY 4.0 terms](https://creativecommons.org/licenses/by/4.0/).

## Download and cleaning

- The explicit downloader obtains the CSV from the [official UCI archive](https://archive.ics.uci.edu/static/public/967/phiusiil%2Bphishing%2Burl%2Bdataset.zip). Local CSV SHA-256 `a236549cd369cd80bd478ff8e1779cbf44c58d5c3f79f7a51a1adbed7d06d1c6`.
- The downloaded CSV contains 56 columns. Ingestion reads only `URL` and `label` and checks the release class counts. UCI defines `label=1` as legitimate and `label=0` as phishing. PhishLens converts these to `is_phishing=0` and `is_phishing=1` respectively.
- Normalization lowercases scheme and hostname, encodes IDNs to ASCII, canonicalizes IP literals, removes the scheme's default port, and represents an empty HTTP path as `/`. It preserves path spelling, query order, escape spelling, fragments, and the trailing DNS root dot. Malformed, ambiguous numeric hosts, non-HTTP(S), and oversized inputs are filtered with aggregate counts.
- For each nonconflicting group of equivalent URLs, ingestion retains one sample and separately counts repeat input strings and additional normalized spellings. If labels disagree, it discards every row for that normalized URL.
- The CSV, hashed grouping manifest, and generated artifacts are stored in ignored local directories. The split manifest hashes domain group keys and should be treated as local metadata.

| Audit | Rows |
| --- | ---: |
| Raw legitimate | 134,850 |
| Raw phishing | 100,945 |
| Invalid URLs removed | 5 |
| Exact duplicate rows removed | 425 |
| Normalized duplicate rows removed | 462 |
| Conflicting rows removed (1 normalized URL) | 2 |
| Retained legitimate | 134,849 |
| Retained phishing | 100,052 |
| Total retained | 234,901 |

## Features and split

`url-lexical-v1` measures canonical URL and host lengths, label depth, character counts, percent encoding, HTTPS and `@` indicators, path depth, query length and field count, Shannon entropy, IP and punycode indicators, and static keyword indicators. The final DNS suffix label is one-hot encoded with rare-category handling learned on training data. Punycode can identify encoded IDNs. URL text alone cannot establish domain age or detect every visually confusable hostname.

Domain grouping uses the ICANN portion of the Public Suffix List shipped with the pinned `tldextract` package, with downloading and caching disabled. Known suffixes use the registrable domain, so tenants of the same private hosting suffix stay together. IPs use the canonical address, with IPv4-mapped IPv6 grouped with IPv4. Unknown multi-label suffixes use the last two labels. Single-label and public-suffix-only hosts use the full canonical host. This run assigned 234,295 URLs to registered domains and 606 to IP groups. [Public Suffix List](https://publicsuffix.org/).

`StratifiedGroupKFold` uses five seeded folds (`967`). Fold 0 is test, fold 1 is validation, and the remaining three are training. The code verifies both classes are present and that groups are disjoint. Group sizes can shift the class balance across folds.

| Partition | URLs | Distinct groups | Legitimate | Phishing | Phishing share |
| --- | ---: | ---: | ---: | ---: | ---: |
| Train | 137,974 | 105,306 | 80,790 | 57,184 | 41.45% |
| Validation | 47,099 | 35,105 | 27,094 | 20,005 | 42.47% |
| Test | 49,828 | 35,096 | 26,965 | 22,863 | 45.88% |

## Evaluation interpretation

Both pipelines fit on training URLs. Validation phishing F1 chooses between logistic regression and histogram gradient boosting, with ties going to logistic regression. The training command scores the selected model on the test partition once. The all-legitimate and all-phishing sanity checks use validation only.

The baseline predicts phishing when the score exceeds 0.5. Raising the threshold can reduce false positives while missing more phishing URLs. Lowering it can improve recall at the cost of more false alarms. A population with a lower phishing prevalence can have lower precision at the same true- and false-positive rates. Treat the scores as uncalibrated.

The domain split tests generalization across domains within this release. URL templates and collection-source patterns can recur across domains. A separate source or time period would be needed to measure transfer beyond PhiUSIIL.

## Measured results

The official run on November 28, 2026 selected logistic regression. The validation comparison uses the fixed Phase 1 threshold.

| Validation model | Precision | Recall | F1 | ROC-AUC |
| --- | ---: | ---: | ---: | ---: |
| Logistic regression | 0.9899 | 0.8435 | 0.9109 | 0.9864 |
| Histogram gradient boosting | 0.9939 | 0.8337 | 0.9068 | 0.9906 |

On the held-out test, logistic regression yielded precision **0.9897**, recall **0.8574**, F1 **0.9188**, and ROC-AUC **0.9851**.

| Actual class | Predicted legitimate | Predicted phishing |
| --- | ---: | ---: |
| Legitimate | 26,760 | 205 |
| Phishing | 3,261 | 19,602 |

Of the 49,828 held-out URLs, 205 legitimate URLs were flagged and 3,261 phishing URLs were missed. The local metrics JSON records the full precision, validation sanity checks, feature version, package versions, and partition details. The local SVG charts the measured validation F1 and test confusion matrix.

## Phase 2 calibration

Phase 2 uses the same CSV and Phase 1 domain manifest. Its calibration fitting, method
comparison, and threshold tuning use separate groups within the original validation partition.
The [model card](model-card.md) records those group counts, validation error analysis, Brier
scores, reliability plots, and threshold trade-offs.
