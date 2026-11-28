# PhishLens portfolio showcase

The showcase presents the Prism interface, recorded demo, local architecture, and measured model results. It serves static HTML, CSS, JavaScript, images, and fonts. Scanning and inference run in the separate local PhishLens application.

## Build and preview

Use Python 3.12 from the repository root. The build uses the standard library and does not require datasets, a model, Node, or the API.

```powershell
python showcase/build.py
python -m http.server 4173 --bind 127.0.0.1 --directory showcase/dist
```

Open http://127.0.0.1:4173/. The generated `showcase/dist/` directory is ignored by Git. All local asset URLs are relative, so the same artifact runs at the GitHub Pages project path `/PhishLens/`. Stop the HTTP server with Ctrl+C.

## Update content

- Replace the approved originals under `docs/screenshots/` and keep the dimensions and alternative text in `showcase/index.html` accurate. Rebuild to copy the originals into the artifact.
- Update published metrics in the showcase only when the root README and model cards contain new verified measurements. Identify the dataset, operating point, and any calibration or transfer limitations.
- The Latin Manrope and Bricolage Grotesque font subsets are copied from the project’s locked Fontsource packages. If the project updates the fonts, sync these subsets and keep their corresponding SIL Open Font License notices in `frontend/public/licenses/`. The build includes both notices.

## Enable GitHub Pages

After you approve publishing and the workflow is on GitHub, open **Settings → Pages** in the existing repository. Under **Build and deployment**, choose **GitHub Actions**. On GitHub Free, the source repository must be public for Pages eligibility. Some paid plans support private source repositories. Treat the generated site as public unless you have configured supported Pages access controls. [GitHub Pages availability and publishing sources](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)

Open **Actions → Publish PhishLens showcase → Run workflow** and select `main`. The workflow uploads only `showcase/dist/` and deploys through the `github-pages` environment. Confirm the deployment succeeded and use its reported URL to verify the site. With the default project domain, the expected address is `https://sahil15-dev.github.io/PhishLens/`. The workflow runs only on manual dispatch.
