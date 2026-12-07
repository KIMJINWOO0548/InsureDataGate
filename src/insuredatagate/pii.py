"""Deterministic PII and mask checks for individual decoded values."""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from heapq import merge
from itertools import groupby

_PII_KINDS = frozenset(("KR_RRN", "KR_ACCOUNT", "PAN", "KR_MOBILE", "EMAIL"))
_LABELED, _VERIFIED, _SUSPECTED = range(3)
_NORMALIZE = {
    **{codepoint: codepoint - 0xFEE0 for codepoint in range(0xFF01, 0xFF5F)},
    **str.maketrans("\u00a0\u202f\u3000\u2010\u2011\u2212", "   ---"),
}
_NUMBER_SEPARATORS = str.maketrans("", "", " -")
_RRN = re.compile(r"(?<!\d)[0-9]{6}-?[1-4][0-9]{6}(?!\d)")
_MOBILE = re.compile(r"(?<![\d+])(?:010|\+82[ -]?10)[ -]?[0-9]{4}[ -]?[0-9]{4}(?!\d)")
_CARD_GROUPS = (
    r"[0-9]{{4}}{sep}(?:[0-9]{{6}}{sep}[0-9]{{4,5}}|"
    r"(?:[0-9]{{4}}{sep}){{2,3}}[0-9]{{1,4}})"
)
# A direct digit-dash-digit link extends the number. An adjacent space extends
# a candidate only when the candidate itself uses spaces between its groups.
_CARD = re.compile(
    r"(?<!\d)(?<!\d-)(?:"
    rf"[0-9]{{13,19}}|{_CARD_GROUPS.format(sep='-')}|"
    rf"(?<!\d ){_CARD_GROUPS.format(sep=' ')}(?! \d)"
    r")(?!\d|-\d)"
)
_CARD_LABEL = re.compile(r"(?<!\w)(?i:카드번호|card_number|pan) *[:=] *")
_ACCOUNT_LABEL = re.compile(
    r"(?<!\w)(?i:계좌번호|account_no|account_num|bank_account) *[:=] *"
)
_ACCOUNT_VALUE = re.compile(r"[0-9]{1,20}(?:-[0-9]{1,20}){0,19}(?!\d|-\d)")
_ACCOUNT_GROUPS = re.compile(r"(?<!\d)(?<!\d-)[0-9]{2,6}(?:-[0-9]{2,6}){1,4}(?!\d|-\d)")
_EMAIL_ATOM = r"[a-zA-Z0-9!#$%&'*+/=?^_`{|}~-]+"
_EMAIL_LABEL = r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
_EMAIL = re.compile(
    r"(?<![\w.!#$%&'*+/=?^`{|}~@-])"
    rf"{_EMAIL_ATOM}(?:\.{_EMAIL_ATOM})*@{_EMAIL_LABEL}(?:\.{_EMAIL_LABEL})+"
    r"(?=\.(?![\w.@-])|[^\w.@-]|$)"
)


@dataclass(frozen=True, slots=True)
class PiiFinding:
    code: str
    kind: str
    severity: str


@dataclass(frozen=True, slots=True)
class _Occurrence:
    start: int
    end: int
    priority: int
    finding: PiiFinding


def scan_scalar(value: str, *, kind: str | None = None) -> tuple[PiiFinding, ...]:
    """Verify an exact mask and scan one string without returning its contents."""
    findings = []
    if kind is not None:
        if kind not in _PII_KINDS:
            raise ValueError("Unknown PII kind")
        if value != f"[REDACTED:{kind}]":
            findings.append(PiiFinding("PII_MASK_INVALID", kind, "FAIL"))
    for line in value.splitlines():
        occurrences = _find_occurrences(line.translate(_NORMALIZE))
        findings.extend(_select_occurrences(occurrences))
    return tuple(findings)


def _find_occurrences(line: str) -> list[_Occurrence]:
    occurrences = []

    def record(match: re.Match[str], kind: str, priority: int = _VERIFIED) -> None:
        finding = (
            PiiFinding("PII_SUSPECTED", kind, "WARN")
            if priority == _SUSPECTED
            else PiiFinding("PII_UNMASKED", kind, "FAIL")
        )
        occurrences.append(_Occurrence(match.start(), match.end(), priority, finding))

    for match in _RRN.finditer(line):
        digits = match.group().translate(_NUMBER_SEPARATORS)
        year = (1900 if digits[6] in "12" else 2000) + int(digits[:2])
        if _valid_date(year, int(digits[2:4]), int(digits[4:6])):
            record(match, "KR_RRN")
    for match in _MOBILE.finditer(line):
        record(match, "KR_MOBILE")
    for match in _EMAIL.finditer(line):
        if match.start() and unicodedata.category(line[match.start() - 1]).startswith(
            "M"
        ):
            continue
        if match.end() < len(line) and unicodedata.category(
            line[match.end()]
        ).startswith("M"):
            continue
        record(match, "EMAIL")
    for match in _CARD.finditer(line):
        digits = match.group().translate(_NUMBER_SEPARATORS)
        if len(digits) <= 19 and _valid_luhn(digits):
            record(match, "PAN")
    for label in _CARD_LABEL.finditer(line):
        match = _CARD.match(line, label.end())
        if match and len(match.group().translate(_NUMBER_SEPARATORS)) <= 19:
            record(match, "PAN", priority=_LABELED)
    for label in _ACCOUNT_LABEL.finditer(line):
        match = _ACCOUNT_VALUE.match(line, label.end())
        if match and 8 <= len(match.group().translate(_NUMBER_SEPARATORS)) <= 20:
            record(match, "KR_ACCOUNT", priority=_LABELED)
    for match in _ACCOUNT_GROUPS.finditer(line):
        groups = match.group().split("-")
        if not 8 <= sum(map(len, groups)) <= 20:
            continue
        if list(map(len, groups)) == [4, 2, 2] and _valid_date(*map(int, groups)):
            continue
        record(match, "KR_ACCOUNT", priority=_SUSPECTED)
    return occurrences


def _valid_date(year: int, month: int, day: int) -> bool:
    try:
        date(year, month, day)
    except ValueError:
        return False
    return True


def _valid_luhn(digits: str) -> bool:
    total = 0
    for index, digit in enumerate(reversed(digits)):
        number = int(digit)
        if index % 2:
            number *= 2
            if number > 9:
                number -= 9
        total += number
    return total % 10 == 0


def _select_occurrences(occurrences: list[_Occurrence]) -> list[PiiFinding]:
    def precedence(occurrence: _Occurrence) -> tuple[int, str]:
        return occurrence.priority, occurrence.finding.kind

    ordered = sorted(
        occurrences, key=lambda item: (*precedence(item), item.start, -item.end)
    )
    accepted: list[_Occurrence] = []
    # Keep disjoint occurrences even when a lower-priority candidate overlaps both.
    for _, candidates in groupby(ordered, key=precedence):
        prior = iter(accepted)
        existing = next(prior, None)
        additions: list[_Occurrence] = []
        for candidate in candidates:
            while existing is not None and existing.end <= candidate.start:
                existing = next(prior, None)
            if existing is not None and existing.start < candidate.end:
                continue
            if additions and additions[-1].end > candidate.start:
                continue
            additions.append(candidate)
        accepted = list(merge(accepted, additions, key=lambda item: item.start))
    return [occurrence.finding for occurrence in accepted]
