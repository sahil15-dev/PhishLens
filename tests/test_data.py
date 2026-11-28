import hashlib
from pathlib import Path

import pytest

from ml.data import ClassCounts, load_dataset, phiusiil_label, verify_uci_release


def test_label_inversion() -> None:
    assert phiusiil_label("0") == 1
    assert phiusiil_label("1") == 0
    with pytest.raises(ValueError, match="must be 0 or 1"):
        phiusiil_label("2")


def test_load_dataset_deduplicates_and_discards_every_conflicting_row(tmp_path: Path) -> None:
    path = tmp_path / "fixture.csv"
    path.write_text(
        "FILENAME,URL,TLDLegitimateProb,label\n"
        "a,https://example.com/a,1,1\n"
        "b,https://example.com/a,0,1\n"
        "c,HTTPS://EXAMPLE.COM:443/a,0,1\n"
        "d,https://bad.example/,1,0\n"
        "e,https://bad.example,0,1\n"
        "f,https://bad.example/,1,0\n"
        "g,ftp://test.example,1,0\n"
        "h,https://test.example/path?x=1&y=2,1,0\n"
        "i,https://test.example/path?y=2&x=1,0,0\n",
        encoding="utf-8",
    )

    dataset = load_dataset(path)
    audit = dataset.audit
    assert audit.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    assert audit.raw_class_counts == ClassCounts(4, 5)
    assert [sample.is_phishing for sample in dataset.samples] == [0, 1, 1]
    assert audit.raw_rows == 9
    assert audit.retained_class_counts == ClassCounts(1, 2)
    assert audit.invalid_url_rows == 1
    assert audit.exact_duplicate_rows == audit.normalized_duplicate_rows == 1
    assert audit.conflicting_urls == 1
    assert audit.conflicting_rows == audit.retained_rows == 3
    assert audit.grouping_rows == {"registered_domain": 1, "unknown_suffix_fallback": 2}
    with pytest.raises(ValueError, match="differ from the documented"):
        verify_uci_release(audit)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("URL,Label\nhttp://example.com,0\n", "exactly one"),
        ("URL,URL,label\na,b,0\n", "exactly one"),
        ("URL,label\nhttp://example.com,2\n", "Unexpected PhiUSIIL label"),
        ("URL,label\nhttp://example.com\n", "Unexpected CSV field count"),
    ],
)
def test_rejects_schema_or_label_changes(tmp_path: Path, content: str, message: str) -> None:
    path = tmp_path / "fixture.csv"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_dataset(path)
