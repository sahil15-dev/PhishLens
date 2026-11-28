"""Parse HTTP(S) URLs and compute versioned lexical features entirely offline."""

import ipaddress
import math
import re
import string
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import urlsplit

import idna
import tldextract

FEATURE_VERSION = "url-lexical-v1"
MAX_URL_LENGTH = 8192
KEYWORDS = ("account", "login", "password", "secure", "signin", "update", "verify", "wallet")
NUMERIC_FEATURES = (
    "url_length",
    "host_length",
    "host_depth",
    "subdomain_depth",
    "dot_count",
    "hyphen_count",
    "digit_count",
    "special_count",
    "percent_encoding_count",
    "has_at",
    "uses_https",
    "path_depth",
    "query_length",
    "query_parameter_count",
    "entropy",
    "is_ip",
    "has_punycode",
    *(f"keyword_{keyword}" for keyword in KEYWORDS),
)
FEATURE_COLUMNS = (*NUMERIC_FEATURES, "tld")

_SUFFIXES = tldextract.TLDExtract(cache_dir=None, suffix_list_urls=())
_INVALID_ESCAPE = re.compile(r"%(?![0-9A-Fa-f]{2})")
_ESCAPE = re.compile(r"%[0-9A-Fa-f]{2}")
_IPV6_AUTHORITY = re.compile(r"\[[^%\[\]]+\](?::[0-9]+)?")
_NUMERIC_TAIL = re.compile(r"(?:[0-9]+|0x[0-9a-f]*)")
_ALPHANUMERIC = frozenset(string.ascii_letters + string.digits)


class InvalidURL(ValueError):
    """A URL cannot be represented unambiguously by this feature extractor."""


@dataclass(frozen=True, slots=True)
class ParsedURL:
    normalized: str
    scheme: str
    host: str
    path: str
    query: str
    is_ip: bool


def parse_url(raw: str) -> ParsedURL:
    if not raw or len(raw) > MAX_URL_LENGTH:
        raise InvalidURL("URL is empty or exceeds the 8192-character limit.")
    if (
        any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in raw)
        or "\\" in raw
        or _INVALID_ESCAPE.search(raw)
    ):
        raise InvalidURL("URL contains whitespace, a control character, or an invalid escape.")

    try:
        parts = urlsplit(raw)
        host = parts.hostname
        port = parts.port
    except ValueError:
        raise InvalidURL("URL has an invalid authority or port.") from None
    if parts.scheme not in {"http", "https"} or not host:
        raise InvalidURL("An absolute HTTP(S) URL with a hostname is required.")

    userinfo, separator, authority = parts.netloc.rpartition("@")
    if "@" in userinfo or authority.endswith(":"):
        raise InvalidURL("URL has an invalid authority.")
    bracketed = authority.startswith("[")
    if bracketed and not _IPV6_AUTHORITY.fullmatch(authority):
        raise InvalidURL("URL has an invalid IPv6 authority.")

    host, is_ip, rooted = _canonical_host(host, bracketed)
    netloc = f"[{host}]" if bracketed else host + ("." if rooted else "")
    default_port = 443 if parts.scheme == "https" else 80
    if port is not None and port != default_port:
        netloc += f":{port}"
    path = parts.path or "/"
    before_fragment, fragment_marker, fragment = raw.partition("#")
    query = f"?{parts.query}" if "?" in before_fragment else ""
    normalized = f"{parts.scheme}://{userinfo}{separator}{netloc}{path}{query}"
    normalized += fragment_marker + fragment
    return ParsedURL(normalized, parts.scheme, host, path, parts.query, is_ip)


def _canonical_host(host: str, bracketed: bool) -> tuple[str, bool, bool]:
    if bracketed:
        try:
            return ipaddress.IPv6Address(host).compressed, True, False
        except ValueError:
            raise InvalidURL("URL has an invalid IPv6 address.") from None

    try:
        ascii_host = idna.encode(host, uts46=True, std3_rules=True).decode("ascii").lower()
    except (idna.IDNAError, UnicodeError):
        raise InvalidURL("URL has an invalid DNS hostname.") from None
    rooted = ascii_host.endswith(".")
    ascii_host = ascii_host.rstrip(".")
    try:
        return ipaddress.IPv4Address(ascii_host).compressed, True, False
    except ipaddress.AddressValueError:
        if _NUMERIC_TAIL.fullmatch(ascii_host.rsplit(".", 1)[-1]):
            raise InvalidURL("URL has an ambiguous numeric hostname.") from None
    return ascii_host, False, rooted


@dataclass(frozen=True, slots=True)
class DomainGroup:
    key: str
    method: str
    subdomain_depth: int
    tld: str


def domain_group(url: ParsedURL) -> DomainGroup:
    if url.is_ip:
        address = ipaddress.ip_address(url.host)
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        return DomainGroup(str(address), "ip_address", 0, "__none__")
    return _dns_group(url.host)


@lru_cache(maxsize=65536)
def _dns_group(host: str) -> DomainGroup:
    suffix = _SUFFIXES(host)
    if suffix.top_domain_under_public_suffix:
        depth = len(suffix.subdomain.split(".")) if suffix.subdomain else 0
        tld = suffix.suffix.rsplit(".", 1)[-1]
        return DomainGroup(suffix.top_domain_under_public_suffix, "registered_domain", depth, tld)
    labels = host.split(".")
    if suffix.suffix or len(labels) == 1:
        return DomainGroup(host, "hostname_fallback", 0, suffix.suffix or "__none__")
    fallback = ".".join(labels[-2:])
    return DomainGroup(fallback, "unknown_suffix_fallback", len(labels) - 2, "__none__")


def extract_features(raw: str) -> dict[str, int | float | str]:
    return features_from_parsed(parse_url(raw))


def features_from_parsed(url: ParsedURL) -> dict[str, int | float | str]:
    value = url.normalized
    group = domain_group(url)
    tokens = f"{url.host} {url.path} {url.query}".casefold()
    entropy = -sum(
        (count / len(value)) * math.log2(count / len(value)) for count in Counter(value).values()
    )
    features: dict[str, int | float | str] = {
        "url_length": len(value),
        "host_length": len(url.host),
        "host_depth": 0 if url.is_ip else len(url.host.split(".")),
        "subdomain_depth": group.subdomain_depth,
        "dot_count": value.count("."),
        "hyphen_count": value.count("-"),
        "digit_count": sum(char in string.digits for char in value),
        "special_count": sum(char not in _ALPHANUMERIC for char in value),
        "percent_encoding_count": len(_ESCAPE.findall(value)),
        "has_at": int("@" in value),
        "uses_https": int(url.scheme == "https"),
        "path_depth": sum(bool(part) for part in url.path.split("/")),
        "query_length": len(url.query),
        "query_parameter_count": sum(bool(field) for field in url.query.split("&")),
        "entropy": entropy,
        "is_ip": int(url.is_ip),
        "has_punycode": int(any(label.startswith("xn--") for label in url.host.split("."))),
        "tld": group.tld,
    }
    features.update({f"keyword_{keyword}": int(keyword in tokens) for keyword in KEYWORDS})
    return features
