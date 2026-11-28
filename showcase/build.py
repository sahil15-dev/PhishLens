"""Assemble the static Pages artifact from the showcase and approved project assets."""

from pathlib import Path
from shutil import copyfile

SHOWCASE = Path(__file__).resolve().parent
ROOT = SHOWCASE.parent
DIST = SHOWCASE / "dist"

SCREENSHOTS = (
    "prism-desktop.png",
    "prism-analysis.png",
    "prism-model-lab.png",
    "prism-dark.png",
    "prism-mobile.png",
    "prism-demo.gif",
)

SOURCES = {
    **{name: SHOWCASE / name for name in ("index.html", "styles.css", "main.js")},
    **{f"assets/{name}": ROOT / "docs/screenshots" / name for name in SCREENSHOTS},
    "assets/prism.svg": ROOT / "frontend/public/prism.svg",
    "assets/fonts/manrope.woff2": SHOWCASE / "fonts/manrope.woff2",
    "assets/fonts/bricolage-grotesque.woff2": SHOWCASE / "fonts/bricolage-grotesque.woff2",
    **{
        f"assets/licenses/{name}": ROOT / "frontend/public/licenses" / name
        for name in ("Bricolage-Grotesque-OFL.txt", "Manrope-OFL.txt")
    },
}


def main() -> None:
    if DIST.is_symlink():
        raise SystemExit("Use a regular showcase/dist directory for the Pages artifact.")
    for path in DIST.rglob("*"):
        relative = path.relative_to(DIST)
        if path.is_symlink() or (path.is_file() and relative.as_posix() not in SOURCES):
            raise SystemExit(f"Unexpected entry in showcase/dist: {relative}")

    for destination, source in SOURCES.items():
        output = DIST / destination
        output.parent.mkdir(parents=True, exist_ok=True)
        copyfile(source, output)

    print(f"Built {len(SOURCES)} static files in showcase/dist")


if __name__ == "__main__":
    main()
