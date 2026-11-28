# Local HTTP API

The base URL is `http://127.0.0.1:8000`. The OpenAPI contract is at `GET /openapi.json`. The [local startup instructions](../README.md#start-the-local-api) cover dependencies, artifacts, and Uvicorn settings.

| Route | Successful result |
| --- | --- |
| `GET /health` | API version, model version, and separate readiness flags for inference, history, and held-out metrics |
| `POST /analyze/url` | Offline calibrated risk, signed explanations, model version, UTC timestamp, and scan UUID |
| `GET /model/metrics` | Held-out classification results, available calibration measurements, selected thresholds, and evaluation metadata |
| `POST /analyze/email` | Experimental text risk, signed explanations, email model version, and UTC timestamp |
| `GET /model/metrics/email` | Recorded FERB holdout and synthetic transfer results, reliability bins, and email thresholds |
| `GET /history` | Paginated records, newest first, with optional risk and calendar-date filters |
| `DELETE /history` | Removes all local scan records and returns `deleted_count` |

## Analyze a URL

Send uncompressed JSON with a single `url` string. The value must be an absolute HTTP(S) URL within the 8,192-character URL limit and the request byte budget.

```json
{"url":"https://example.com/"}
```

The sample below uses the saved Phase 2 model and shows two of its returned reasons. Each explanation aligns with the feature at the same list index. Contributions are signed changes on the base logistic model's log-odds scale.

```json
{
  "scan_id": "6e88832b-f232-467a-b8fa-0223e9834e3d",
  "risk_score": 4.254813263873806,
  "risk_category": "Low Risk",
  "explanations": [
    "The URL uses HTTPS. This pushed the model away from phishing.",
    "Hostname label count (2) is below the training average (3.16282). This pushed the model toward phishing."
  ],
  "top_contributing_features": [
    {"feature": "uses_https", "direction": "decreases_risk", "log_odds": -3.803},
    {"feature": "host_depth", "direction": "increases_risk", "log_odds": 3.639}
  ],
  "model_version": "phiusiil-logistic-cd3a3dc9a6d5",
  "timestamp": "2026-11-28T10:43:54.381071Z"
}
```

The illustrative contribution values are rounded here. The response uses the predictor's full precision. The score is calibrated probability multiplied by 100. The active model uses Low Risk below 17.3, Suspicious from 17.3 to below 85.3, and Likely Phishing from 85.3. See the [model card](model-card.md) for false positives and uncertainty.

## Analyze an email

Send uncompressed JSON with `body` (required, 1 to 12,000 characters), `subject` (optional, up to 300), and `sender` (optional email address, up to 320). The total byte limit also applies.

```json
{"subject":"Example reminder","body":"Please review your account details."}
```

The scorer uses the subject and message text. Sender values are excluded from scoring. The result gives the experimental score on a 0 to 100 scale, the risk tier, and signed contributions for categories of wording. Email requests create no history entry and the response omits `scan_id`. Keep the [benchmark limitations](email-model.md) in mind when interpreting scores.

## Health and metrics

`GET /health` returns HTTP 200 with `status: "ok"` when the predictor, history, and baseline metrics are ready. `status: "degraded"` identifies incomplete readiness, and the individual flags identify unavailable capabilities. Artifacts are loaded at startup. Restart the application to pick up replacement files.

In `GET /model/metrics`, top-level precision, recall, F1, ROC-AUC, and the confusion matrix come from the Phase 1 held-out test at raw score > 0.50. Confusion matrix rows are actual labels and columns are predicted labels, in the returned label order. `calibration.held_out` contains measured Brier scores and reliability bins. `calibration.operating_points` gives precision, recall, false-positive rate, and counts for the two Phase 2 cutoffs. `thresholds` are probabilities on a 0–1 scale. Calibration is `null` when its report is missing or incompatible. An unavailable baseline returns HTTP 503.

`email_model_ready` reports email inference readiness independently of the URL status. Missing email inference or metrics returns HTTP 503 for the corresponding route. The email metrics report provides `held_out`, `transfer`, and `thresholds`. Each evaluation includes the likely and warning operating points, raw and calibrated Brier scores, and reliability bins.

## History

`GET /history?page=1&page_size=20&risk_category=Suspicious&start_date=2026-11-01&end_date=2026-11-30`

Dates are inclusive UTC calendar days. Page size is 1–100, with a default of 20. `total` counts all matching records before pagination. An empty page returns an empty `items` list. Each item contains `scan_id`, `url_id`, `risk_score`, `risk_category`, `model_version`, and `timestamp`. `DELETE /history` returns an object such as `{"deleted_count":1}`.

## Errors

```json
{"error":{"code":"invalid_url","message":"Provide a valid absolute HTTP(S) URL."}}
```

| HTTP status | Meaning |
| --- | --- |
| 400 | Invalid HTTP body-length declaration or failed CORS preflight |
| 403 | Disallowed peer, host, or browser origin |
| 404 / 405 | Unknown route or method |
| 408 | Body read timed out |
| 413 | Request exceeded the byte limit |
| 415 | Expected uncompressed JSON |
| 422 | Invalid request fields, URL, or filters |
| 429 | Local rate limit exceeded, with `Retry-After` in seconds |
| 500 | Unexpected application failure |
| 503 | Model, metrics, or scan history unavailable |
