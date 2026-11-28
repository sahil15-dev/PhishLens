"""Render evidence for signed contributions on the uncalibrated log-odds scale."""

from dataclasses import dataclass
from typing import Literal

EXPLANATION_VERSION = "standardized-log-odds-v1"
REASONS_PER_DIRECTION = 3

_MEASURES = {
    "url_length": "URL length",
    "host_length": "Hostname length",
    "host_depth": "Hostname label count",
    "subdomain_depth": "Subdomain depth",
    "dot_count": "Dot count",
    "hyphen_count": "Hyphen count",
    "digit_count": "Digit count",
    "special_count": "Non-alphanumeric character count",
    "percent_encoding_count": "Percent-encoded sequence count",
    "path_depth": "Path segment count",
    "query_length": "Query-string length",
    "query_parameter_count": "Query parameter count",
    "entropy": "Character entropy",
}
_BINARY = {
    "has_at": ("The URL contains no @ character.", "The URL contains an @ character."),
    "uses_https": ("The URL uses HTTP.", "The URL uses HTTPS."),
    "is_ip": ("The host is written as a name.", "The host is a literal IP address."),
    "has_punycode": ("The hostname has no Punycode label.", "The hostname uses Punycode."),
}


@dataclass(frozen=True, slots=True)
class Contribution:
    feature: str
    value: int | float | str
    reference: float | None
    log_odds: float


@dataclass(frozen=True, slots=True)
class Reason:
    feature: str
    direction: Literal["increases_risk", "decreases_risk"]
    log_odds: float
    text: str


def _evidence(term: Contribution) -> str:
    feature, value = term.feature, term.value
    if feature == "tld":
        if value == "__none__":
            return "The URL has no recognized public suffix."
        return f"The URL's public suffix ends in .{value}."
    if feature in _BINARY:
        return _BINARY[feature][int(value)]
    if feature.startswith("keyword_"):
        word = feature.removeprefix("keyword_")
        if value:
            return f"The text '{word}' appears in the hostname, path, or query."
        return f"The hostname, path, and query contain no '{word}' text."
    assert term.reference is not None
    comparison = "above" if float(value) > term.reference else "below"
    return (
        f"{_MEASURES[feature]} ({float(value):.6g}) is {comparison} "
        f"the training average ({term.reference:.6g})."
    )


def strongest_reasons(
    terms: tuple[Contribution, ...],
) -> tuple[tuple[Reason, ...], tuple[Reason, ...]]:
    increasing: list[Reason] = []
    decreasing: list[Reason] = []
    for term in sorted(terms, key=lambda item: (-abs(item.log_odds), item.feature)):
        if abs(term.log_odds) <= 1e-12:
            continue
        evidence = _evidence(term)
        if term.log_odds > 0:
            increasing.append(
                Reason(
                    term.feature,
                    "increases_risk",
                    term.log_odds,
                    f"{evidence} This pushed the model toward phishing.",
                )
            )
        else:
            decreasing.append(
                Reason(
                    term.feature,
                    "decreases_risk",
                    term.log_odds,
                    f"{evidence} This pushed the model away from phishing.",
                )
            )
    return tuple(increasing[:REASONS_PER_DIRECTION]), tuple(decreasing[:REASONS_PER_DIRECTION])
