"""Download the official PhiUSIIL archive and extract its one expected CSV member."""

import argparse
import hashlib
import sys
from http.client import HTTPMessage
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import IO
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import BadZipFile, ZipFile

from ml.source import CSV_NAME, DEFAULT_DATA, SOURCE_ARCHIVE


class UciRedirects(HTTPRedirectHandler):
    def redirect_request(
        self,
        req: Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> Request | None:
        target = urlsplit(newurl)
        if target.scheme != "https" or target.netloc != "archive.ics.uci.edu":
            raise URLError("Dataset download attempted to redirect outside the UCI origin.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def copy_bounded(source: IO[bytes], target: IO[bytes], maximum_bytes: int) -> str:
    digest = hashlib.sha256()
    size = 0
    while chunk := source.read(1024 * 1024):
        size += len(chunk)
        if size > maximum_bytes:
            raise ValueError("UCI file exceeds the expected size limit.")
        target.write(chunk)
        digest.update(chunk)
    return digest.hexdigest()


def download(output: Path) -> str:
    if output.exists():
        raise FileExistsError("The dataset output already exists. Choose a fresh path.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as directory:
        archive_path = Path(directory) / "uci.zip"
        csv_path = Path(directory) / CSV_NAME
        opener = build_opener(UciRedirects())
        with opener.open(SOURCE_ARCHIVE, timeout=60) as response, archive_path.open("wb") as file:
            copy_bounded(response, file, maximum_bytes=25 * 1024 * 1024)
        with ZipFile(archive_path) as archive:
            members = [item for item in archive.infolist() if item.filename == CSV_NAME]
            if len(members) != 1:
                raise ValueError("The archive does not contain exactly one expected PhiUSIIL CSV.")
            with archive.open(members[0]) as source, csv_path.open("wb") as target:
                digest = copy_bounded(source, target, maximum_bytes=100 * 1024 * 1024)
        if output.exists():
            raise FileExistsError("The dataset output already exists. Choose a fresh path.")
        csv_path.rename(output)
    return digest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_DATA)
    args = parser.parse_args()
    try:
        digest = download(args.output)
    except (OSError, ValueError, BadZipFile) as exc:
        print(f"Dataset download failed: {exc}", file=sys.stderr)
        return 1
    print(f"Saved {args.output} (SHA-256 {digest})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
