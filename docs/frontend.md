# PhishLens Prism

Prism is the local React interface for the PhishLens FastAPI service. It uses hash navigation so the Vite build can be served from a static origin. The interface uses an original prism mark, responsive layouts, self-hosted Bricolage Grotesque and Manrope variable fonts, and light and dark themes. The build includes the SIL Open Font License 1.1 notices for [Bricolage Grotesque](../frontend/public/licenses/Bricolage-Grotesque-OFL.txt) and [Manrope](../frontend/public/licenses/Manrope-OFL.txt).

## Start locally

Install the Python dependencies and generate the model artifacts using the [repository quickstart](../README.md#clean-checkout-setup). An existing Phase 2 JSON model and both saved metric reports are sufficient to start the application.

In PowerShell at the repository root, allow the frontend origin and start the API.

```powershell
$env:PHISHLENS_CORS_ORIGINS='["http://127.0.0.1:5173"]'
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

In another terminal, use a compatible Node version from `frontend/package.json`, then start Vite.

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev
```

Open [the local interface](http://127.0.0.1:5173). For an alternate loopback API origin, copy `frontend/.env.example` to `frontend/.env.local`, set `VITE_PHISHLENS_API_URL`, and restart Vite. Vite exposes this value to the browser, so it is suitable for public configuration values such as a loopback URL. A production preview uses port 4173 by default. Add that exact origin to the API allowlist when using the preview.

## Screens

| Screen | Data and interactions |
| --- | --- |
| Scan | Submit an HTTP(S) URL explicitly. View a calibrated score, named risk tier, signed reasons, model version, and analysis time. |
| Email | Switch to Email in Scan to inspect the experimental score and signed wording contributions. In Model Lab, the Email view pairs the FERB holdout with the weaker synthetic transfer results. |
| History | Browse saved metadata, apply server-side risk and UTC date filters, search identifiers within the current page, and confirm before clearing history. |
| Model Lab | Inspect the held-out baseline, confusion matrix, calibration reliability bins, risk thresholds, and limitations from the model metrics response. |
| How it works | Follow the lexical feature, logistic scoring, calibration, and explanation sequence. Read about privacy and scope. |

The frontend validates responses from the existing [HTTP API](api.md) and handles unreachable or degraded services, missing optional measurements, rate limits, and request timeouts. A scan keeps the entered URL and its result in page memory. The theme is the only preference saved in browser storage. History displays scan references and keyed fingerprints, and the filters and displayed times use UTC. The score reflects lexical patterns and PhiUSIIL calibration. Its performance can change on URLs collected elsewhere.

## Verification

Run these commands from the repository root.

```powershell
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run format:check
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
```

The frontend tests use isolated response fixtures. Browser verification used Chrome with the saved model and a temporary SQLite database. Screenshots show the actual local product, including a measured scan of the reserved `example.net` address and the held-out Model Lab report.

- [Desktop scanner](screenshots/prism-desktop.png)
- [Mobile scanner](screenshots/prism-mobile.png)
- [Dark theme](screenshots/prism-dark.png)
- [Explained scan](screenshots/prism-analysis.png)
- [Model Lab](screenshots/prism-model-lab.png)
