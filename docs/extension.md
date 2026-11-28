# PhishLens Prism Chrome extension

Prism scores the active tab’s HTTP or HTTPS address when you select **Analyze tab**. It displays the existing URL model’s calibrated risk score, classification, and explanations. The current release runs as an unpacked Manifest V3 extension in desktop Chrome 120 or later.

## Install locally

1. From the repository root, build the package with the locked frontend dependencies already installed. See the [frontend setup](frontend.md) if those dependencies are missing.

   ```powershell
   npm.cmd --prefix extension run build
   ```

2. Open `chrome://extensions` in Chrome and enable **Developer mode**. Select **Load unpacked** and choose `extension/dist`. Copy the extension ID from its card. Pin **PhishLens Prism** from Chrome’s Extensions menu for quick access.
3. In PowerShell at the repository root, set the exact extension origin and start the existing local backend. Replace `<extension-id>` with the 32-character ID. Keep the origin free of a trailing slash.

   ```powershell
   $env:PHISHLENS_EXTENSION_ORIGIN='chrome-extension://<extension-id>'
   .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
   ```

4. Open the toolbar popup from an HTTP or HTTPS tab and choose **Analyze tab**. If you rebuild the package, reload it on `chrome://extensions`. If Chrome assigns a different ID, update the setting and restart the API.

The API needs the saved Phase 2 URL inference artifact. Keep `PHISHLENS_CORS_ORIGINS` as configured for your web dashboard. Chrome internal pages, local files, and pages whose URL Chrome withholds are unsupported.

## Use with Docker

Start the [Docker Compose stack](docker.md) and build and load this extension on the host. After setting the exact extension origin, run `docker compose up -d` to apply it. The popup uses the same local API on port 8000.

## Data and permission boundary

Chrome’s `activeTab` permission grants temporary access when you invoke the toolbar action. The popup reads the URL only when you select **Analyze tab**. It does not read page content or keep results after closing. There are no background scripts, content scripts, polling, or extension storage.

The manifest grants access to HTTP on `127.0.0.1`. The popup’s content security policy limits connections to port 8000, and the client sends the address only to `POST /analyze/url`. The request omits cookies and the referrer, and it rejects redirects. Fonts and scripts are packaged locally.

The full address is sent as text to FastAPI, where the model scores it offline. As with a web scan, the API keeps only standard local history metadata, including an HMAC identifier, score, model version, and time. A result is an estimate based on URL syntax. Opening the popup does not trigger analysis or block navigation. See the [URL model card](model-card.md) and [backend privacy notes](security.md).

## Verify

```powershell
npm.cmd --prefix extension test
npm.cmd --prefix extension run lint
npm.cmd --prefix extension run format:check
npm.cmd --prefix extension run typecheck
npm.cmd --prefix extension run build
```

For a browser check, load the built extension, set the matching origin, and open a local HTTP tab. Confirm the popup opens without a scan, then choose **Analyze tab** and verify the score, classification, and explanations. Try a Chrome internal page for the unsupported state. Stop the backend to exercise the connection error, then restart it and retry.

The package is distributed locally as an unpacked folder. It requires the local backend and URL model, and supports URL scanning only.
