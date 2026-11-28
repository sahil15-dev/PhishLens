"""Fetch the pinned, CC BY 4.0 email benchmark files."""

import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

DATA = Path("data/email")
FILES = (
    (20055767, "ferb.csv", "30b98cd1d542272ef3b3e750569e8863"),
    (23954793, "Phishing_validation_emails_v3.csv", "7047687b5a0040907f40b8728cfd3d68"),
    (23954793, "phishing_v3_metadata.csv", "3b79f7817d7f9f631032689c506b3414"),
)
MAX_BYTES = 15_000_000


def checked_digest(raw: bytes, expected: str) -> str:
    if len(raw) > MAX_BYTES or hashlib.md5(raw, usedforsecurity=False).hexdigest() != expected:
        raise ValueError("Email dataset does not match the pinned Zenodo release.")
    return hashlib.sha256(raw).hexdigest()


def download(record: int, name: str, expected: str) -> str:
    DATA.mkdir(parents=True, exist_ok=True)
    target = DATA / name
    if target.exists():
        with target.open("rb") as file:
            return checked_digest(file.read(MAX_BYTES + 1), expected)
    url = f"https://zenodo.org/records/{record}/files/{name}?download=1"
    request = Request(url, headers={"User-Agent": "PhishLens/1.0 dataset setup"})
    with urlopen(request, timeout=60) as response:
        final = urlsplit(response.geturl())
        if final.scheme != "https" or final.hostname != "zenodo.org":
            raise ValueError("Unexpected dataset download origin.")
        raw = response.read(MAX_BYTES + 1)
    digest = checked_digest(raw, expected)
    with NamedTemporaryFile(dir=DATA, delete=False) as file:
        temporary = Path(file.name)
        file.write(raw)
    try:
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return digest


def main() -> None:
    for record, name, expected in FILES:
        print(f"{name} SHA-256 {download(record, name, expected)}")


if __name__ == "__main__":
    main()
