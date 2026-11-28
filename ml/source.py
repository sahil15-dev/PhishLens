"""Documented provenance for the official Phase 1 dataset release."""

from pathlib import Path

SOURCE_PAGE = "https://archive.ics.uci.edu/dataset/967/phiusiil+phishing+url+dataset"
SOURCE_ARCHIVE = (
    "https://archive.ics.uci.edu/static/public/967/phiusiil%2Bphishing%2Burl%2Bdataset.zip"
)
CSV_NAME = "PhiUSIIL_Phishing_URL_Dataset.csv"
DEFAULT_DATA = Path("data") / "raw" / CSV_NAME

UCI_SOURCE = {
    "name": "PhiUSIIL Phishing URL (Website)",
    "authors": "Arvind Prasad and Shalini Chandra",
    "year": "2024",
    "source_url": SOURCE_PAGE,
    "download_url": SOURCE_ARCHIVE,
    "doi": "10.1016/j.cose.2023.103545",
    "license": "CC BY 4.0",
    "license_url": "https://creativecommons.org/licenses/by/4.0/",
}
