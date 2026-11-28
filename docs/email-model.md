# Experimental email model

Phase 5 provides offline, text-only research inference. The saved model, `email-7bb7713c49e77289`, uses unigram TF-IDF and logistic regression on subjects and message bodies. Explanations group signed feature contributions. The scorer excludes the optional sender address and does not assess sender authenticity, attachments, or link destinations. Email text and results are excluded from scan history.

## Data and evaluation

- **FERB v1.0**, by Cardoso, Maia, and Pra?a, simulates city council email. The pinned `ferb.csv` has 9,480 rows, of which 4,708 are labeled phishing. PhishLens normalizes text, removes duplicates and conflicting labels, and groups records by normalized subject, source filename, or near-duplicate wording. It uses separate grouped fit, calibration, development, and test splits. [FERB, Zenodo DOI 10.5281/zenodo.20055767](https://zenodo.org/records/20055767).
- **Phishing Validation Emails v3**, by Miltchev, Rangelov, and Genchev, supplies the transfer benchmark. PhishLens used the 1,900 messages tagged `generated_v3` across 52 templates and excluded the 100 `original_v1` messages with uncertain provenance. The transfer run found no near-duplicate overlap under the project's text matching rule. [Phishing Validation Emails v3, Zenodo DOI 10.5281/zenodo.23954793](https://zenodo.org/records/23954793).

Both releases are licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The datasets and artifacts stay local. The model fitted sigmoid calibration on the FERB calibration split and selected thresholds on the separate development split before evaluating either benchmark.

| Recorded evaluation | Messages | Precision | Recall | F1 | Raw Brier | Calibrated Brier |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| FERB holdout | 2,980 | 0.9988 | 1.0000 | 0.9994 | 0.0018 | 0.0007 |
| Phishing Validation Emails v3 synthetic transfer | 1,900 | 0.5958 | 0.7032 | 0.6451 | 0.3542 | 0.4527 |

Precision, recall, and F1 use the Likely Phishing cutoff. The recorded scores use Low Risk below 99.4, Suspicious from 99.4 to below 99.5, and Likely Phishing from 99.5 out of 100. These cutoffs reflect the FERB development split. On the separate benchmark, the likely cutoff missed 290 phishing messages and flagged 466 legitimate messages. Lower Brier is better. Calibration improved on FERB and worsened on transfer. Both benchmarks are synthetic English text. Scores are unsuitable as stand-alone protection, and the performance of this model on real inboxes is unknown.

## Acquisition and future evaluation

AVG interrupted acquisition of the candidate DIFrauD release from the Hugging Face CDN. The reported detection was `HTML:Bayfraud-AB [Trj]`. The attempted source was `difraud/difraud` at revision `aaaf94b336c563a14806bb4f3f58727bed9ed8d4`, including the requested `phishing/train.jsonl` path. DIFrauD stayed out of training and evaluation. The saved FERB artifact and its metrics were retained.

Before a new evaluation, verify the licensing, collection consent, anonymization, message provenance, file checksums, and local malware scan status of any candidate real-world corpus. Use authorized representative benign and phishing email, separate campaigns and near-duplicate templates, and reserve newer messages for a locked test. Report missed phishing, false alarms, and calibration across sources before setting any production thresholds.

## Offline reproduction

From the repository root with the Python environment installed, acquire the three pinned CSVs from Zenodo or place previously verified copies in `data/email/`. The downloader checks the publisher’s file checksums and records SHA-256. It leaves an existing file in place and checks it before use. Use `--check-data` to verify files offline before training. This workflow uses the FERB and v3 transfer releases only.

```powershell
.\.venv\Scripts\python.exe -m scripts.download_email_data
.\.venv\Scripts\python.exe -m ml.train_email --check-data
```

The saved `ml/artifacts/email/inference.json` has SHA-256 `7bb7713c49e772894d36cd460152bbacf35da5acf1f5e6cd83d40de0f226a7ad`. It and the matching `metrics.json` can serve inference and the recorded report without training. To reproduce the experiment later from those verified CSVs, use a fresh directory as shown below. The command runs offline.

```powershell
.\.venv\Scripts\python.exe -m ml.train_email --data data/email --output ml/artifacts/email-replay
```
