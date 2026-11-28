import pytest

from ml.features import (
    FEATURE_COLUMNS,
    MAX_URL_LENGTH,
    InvalidURL,
    domain_group,
    extract_features,
    parse_url,
)


def test_features_derive_from_parsed_url() -> None:
    features = extract_features(
        "https://notice@example.test/a-b/verify?ticket=10%2F&next=%252F&&empty#here"
    )
    assert set(features) == set(FEATURE_COLUMNS)
    assert features["has_at"] == 1
    assert features["path_depth"] == 2
    assert features["query_parameter_count"] == 3
    assert features["percent_encoding_count"] == 2
    assert features["uses_https"] == 1
    assert features["keyword_verify"] == 1
    assert features["keyword_password"] == 0
    assert features["hyphen_count"] == 1
    assert features["digit_count"] == 6
    entropy = features["entropy"]
    assert isinstance(entropy, float)
    assert 0 < entropy < 8


def test_idn_and_url_components_are_preserved() -> None:
    raw = "HTTPS://BÜCHER.DE:443/a?ref=%252F&raw=%FF#Keep%2f"
    parsed = parse_url(raw)
    assert parsed.normalized == "https://xn--bcher-kva.de/a?ref=%252F&raw=%FF#Keep%2f"
    assert parse_url("https://example.com?#").normalized == "https://example.com/?#"
    assert parse_url("https://example.com.:8443").normalized == "https://example.com.:8443/"
    assert extract_features(raw)["has_punycode"] == 1
    assert extract_features(raw)["tld"] == "de"


@pytest.mark.parametrize(
    ("url", "key", "method", "depth"),
    [
        ("https://a.b.example.co.uk", "example.co.uk", "registered_domain", 2),
        ("https://one.blogspot.com", "blogspot.com", "registered_domain", 1),
        ("http://localhost:8000", "localhost", "hostname_fallback", 0),
        ("https://a.example.invalid", "example.invalid", "unknown_suffix_fallback", 1),
        ("http://127.0.0.1", "127.0.0.1", "ip_address", 0),
        ("http://[::ffff:127.0.0.1]", "127.0.0.1", "ip_address", 0),
        ("http://[2001:0DB8:0:0::1]", "2001:db8::1", "ip_address", 0),
    ],
)
def test_domain_groups(url: str, key: str, method: str, depth: int) -> None:
    group = domain_group(parse_url(url))
    assert (group.key, group.method, group.subdomain_depth) == (key, method, depth)
    assert extract_features(url)["is_ip"] == int(method == "ip_address")


@pytest.mark.parametrize(
    "url",
    [
        "",
        "example.com",
        "ftp://example.com",
        "http:///path",
        "http://.example.com",
        "https://example.com:65536",
        "https://example.com:",
        "https://exam_ple.com",
        "https://example.com\\bad",
        "https://example.com/a%2",
        "https://example.com/a%zz",
        " https://example.com",
        "https://example.com/a\tb",
        "http://user@@example.com",
        "http://[fe80::1%25local]/",
        "http://[::1]garbage/",
        "http://[::1]:invalid/",
        "http://127.1/",
        "http://0x7f000001/",
        "http://0177.0.0.1/",
    ],
)
def test_invalid_urls_return_redacted_error(url: str) -> None:
    with pytest.raises(InvalidURL) as error:
        extract_features(url)
    assert not url or url not in str(error.value)


def test_input_length_limit() -> None:
    prefix = "https://example.com/"
    limit = prefix + "a" * (MAX_URL_LENGTH - len(prefix))
    assert extract_features(limit)["url_length"] == MAX_URL_LENGTH
    with pytest.raises(InvalidURL, match="exceeds"):
        extract_features(limit + "a")
