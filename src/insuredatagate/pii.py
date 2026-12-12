"""Deterministic PII and mask checks for individual decoded values."""

import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

_PII_KINDS = frozenset(("KR_RRN", "KR_ACCOUNT", "PAN", "KR_MOBILE", "EMAIL"))
_DIGIT = re.compile("[0-9]")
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
# Only an explicit account label admits single-space groups. A following
# number extends the run unless it starts a separate amount or date.
_CURRENCY = r"(?:[천만억]?원|달러|(?i:KRW|USD))\b"
_SEPARATE_NUMBER = (
    rf"[0-9]{{1,20}}(?:[.,]\d| *{_CURRENCY})"
    r"|[0-9]{4}[-/][0-9]{2}[-/][0-9]{2}(?!\d)"
)
_ACCOUNT_SPACED = re.compile(
    r"[0-9]{2,6}(?: [0-9]{2,6}){1,4}"
    rf"(?!\d|[,./-]\d| *{_CURRENCY})"
    rf"(?:(?! \d)|(?= (?:{_SEPARATE_NUMBER})))"
)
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
    finding: PiiFinding


_UNMASKED = {kind: PiiFinding("PII_UNMASKED", kind, "FAIL") for kind in _PII_KINDS}
_ACCOUNT_WARNING = PiiFinding("PII_SUSPECTED", "KR_ACCOUNT", "WARN")


def scan_scalar(value: str, *, kind: str | None = None) -> tuple[PiiFinding, ...]:
    """Verify an exact mask and scan one string without returning its contents."""
    return tuple(iter_findings(value, kind=kind))


def iter_findings(value: str, *, kind: str | None = None) -> Iterator[PiiFinding]:
    """Yield a mask violation first, then each independent hit in source order."""
    if kind is not None:
        if kind not in _PII_KINDS:
            raise ValueError("Unknown PII kind")
        if value != f"[REDACTED:{kind}]":
            yield PiiFinding("PII_MASK_INVALID", kind, "FAIL")
    for line in value.splitlines():
        if not line.isascii():
            line = line.translate(_NORMALIZE)
        for occurrence in _find_occurrences(line):
            yield occurrence.finding


def _find_occurrences(line: str) -> Iterator[_Occurrence]:
    # Each detector produces disjoint spans ordered by start. Merge by policy
    # precedence (then by kind), holding only one pending hit per detector.
    accepted = iter(())
    numbers = len(line) >= 8 and _DIGIT.search(line) is not None
    if numbers and (":" in line or "=" in line):
        accepted = _prefer(_labeled_accounts(line), _labeled_cards(line))
    if "@" in line:
        accepted = _prefer(accepted, _emails(line))
    if numbers:
        mobiles = (
            _Occurrence(m.start(), m.end(), _UNMASKED["KR_MOBILE"])
            for m in _MOBILE.finditer(line)
        )
        accepted = _prefer(accepted, mobiles)
        accepted = _prefer(accepted, _residents(line))
        accepted = _prefer(accepted, _cards(line))
        accepted = _prefer(accepted, _suspected_accounts(line))
    return accepted


def _prefer(
    stronger: Iterator[_Occurrence], weaker: Iterator[_Occurrence]
) -> Iterator[_Occurrence]:
    """Keep only weaker spans that do not overlap any accepted stronger hit."""
    current = next(stronger, None)
    for candidate in weaker:
        while current is not None and current.end <= candidate.start:
            yield current
            current = next(stronger, None)
        if current is None or current.start >= candidate.end:
            yield candidate
    if current is not None:
        yield current
        yield from stronger


def _residents(line: str) -> Iterator[_Occurrence]:
    for match in _RRN.finditer(line):
        digits = match.group().translate(_NUMBER_SEPARATORS)
        year = (1900 if digits[6] in "12" else 2000) + int(digits[:2])
        if _valid_date(year, int(digits[2:4]), int(digits[4:6])):
            yield _Occurrence(match.start(), match.end(), _UNMASKED["KR_RRN"])


def _emails(line: str) -> Iterator[_Occurrence]:
    for match in _EMAIL.finditer(line):
        if match.start() and unicodedata.category(line[match.start() - 1]).startswith(
            "M"
        ):
            continue
        if match.end() < len(line) and unicodedata.category(
            line[match.end()]
        ).startswith("M"):
            continue
        yield _Occurrence(match.start(), match.end(), _UNMASKED["EMAIL"])


def _cards(line: str) -> Iterator[_Occurrence]:
    for match in _CARD.finditer(line):
        digits = match.group().translate(_NUMBER_SEPARATORS)
        if len(digits) <= 19 and _valid_luhn(digits):
            yield _Occurrence(match.start(), match.end(), _UNMASKED["PAN"])


def _labeled_cards(line: str) -> Iterator[_Occurrence]:
    for label in _CARD_LABEL.finditer(line):
        match = _CARD.match(line, label.end())
        if match and len(match.group().translate(_NUMBER_SEPARATORS)) <= 19:
            yield _Occurrence(match.start(), match.end(), _UNMASKED["PAN"])


def _labeled_accounts(line: str) -> Iterator[_Occurrence]:
    for label in _ACCOUNT_LABEL.finditer(line):
        match = _ACCOUNT_SPACED.match(line, label.end()) or _ACCOUNT_VALUE.match(
            line, label.end()
        )
        if match and 8 <= len(match.group().translate(_NUMBER_SEPARATORS)) <= 20:
            yield _Occurrence(match.start(), match.end(), _UNMASKED["KR_ACCOUNT"])


def _suspected_accounts(line: str) -> Iterator[_Occurrence]:
    for match in _ACCOUNT_GROUPS.finditer(line):
        groups = match.group().split("-")
        if not 8 <= sum(map(len, groups)) <= 20:
            continue
        if list(map(len, groups)) == [4, 2, 2] and _valid_date(*map(int, groups)):
            continue
        yield _Occurrence(match.start(), match.end(), _ACCOUNT_WARNING)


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
