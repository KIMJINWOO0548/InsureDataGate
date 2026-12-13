"""Construct a public v2 report from generated coordinates and fixed codes."""

import re
from bisect import bisect_right
from collections import Counter

SCHEMA_VERSION = "insuredatagate.report.v2"
POLICY_VERSION = "insuredatagate.policy.v1"
GATES = ("integrity", "pii", "contract")
DETAIL_LIMIT = 200
_SEVERITIES = {
    "CONTRACT_COLUMN_ADDED": "INFO",
    "CONTRACT_LOW_SAMPLE": "INFO",
    "PII_SUSPECTED": "WARN",
}
KINDS = {"KR_RRN", "KR_ACCOUNT", "PAN", "KR_MOBILE", "EMAIL"}
CODES = {
    "integrity": {
        "CHECK_NOT_RUN",
        "DUPLICATE_CASE",
        "DUPLICATE_GOLD",
        "DUPLICATE_ROLE",
        "DUPLICATE_SOURCE",
        "EMPTY_SPLIT",
        "FILE_READ",
        "GOLD_APPROVAL",
        "GROUP_LEAKAGE",
        "HASH_MISMATCH",
        "INPUT_LEAKAGE",
        "INVALID_JSON",
        "INVALID_JSONL",
        "INVALID_UTF8",
        "MISSING_GOLD",
        "RECORD_COUNT",
        "SCHEMA",
        "SELF_REVIEW",
        "SOURCE_APPROVAL",
        "SOURCE_REFERENCE",
        "UNMATCHED_GOLD",
        "UNSAFE_PATH",
        "V2_MANIFEST_REQUIRED",
    },
    "contract": {
        "CHECK_NOT_RUN",
        "CONTRACT_COLUMN_ADDED",
        "CONTRACT_COLUMN_CHANGED",
        "CONTRACT_COLUMN_REMOVED",
        "CONTRACT_COLUMNS_INVALID",
        "CONTRACT_DATASET_MISMATCH",
        "CONTRACT_INVALID",
        "CONTRACT_LOW_SAMPLE",
        "CONTRACT_NULL_CAP",
        "CONTRACT_NULL_REQUIRED",
        "CONTRACT_NULL_SPIKE",
        "CONTRACT_PIN_INVALID",
        "CONTRACT_PIN_MISMATCH",
        "CONTRACT_READ",
        "CONTRACT_REQUIRED",
        "CONTRACT_REQUIRED_ADDED",
        "CONTRACT_ROLE_CONFLICT",
        "CONTRACT_ROW_SHAPE",
        "CONTRACT_VALUE_TYPE",
    },
    "pii": {"CHECK_NOT_RUN", "PII_MASK_INVALID", "PII_SUSPECTED", "PII_UNMASKED"},
}

_INDEX = r"\[([1-9][0-9]{0,6})\]"
_KEYS = rf"keys{_INDEX}"
_REF = rf"(?:path|sha256|{_KEYS})"
_LOCATION = re.compile(
    rf"manifest(?:\.(?:schema_version|dataset_id|version|synthetic|columns|{_KEYS}|"
    rf"(?:cases|gold)(?:\.{_REF})?|sources(?:{_INDEX}(?:\.(?:{_REF}|source_id|license|status|approved_by))?)?))?"
    rf"|contract|sources{_INDEX}\.lines{_INDEX}"
    rf"|(?:cases|gold){_INDEX}(?:\.(?:case_id|group_id|split|source_ids|input|created_by|expected|review_status|"
    rf"reviewed_by|attributes(?:{_INDEX})?|{_KEYS}))?"
    rf"|(?:baseline|candidate)\.(?:cases|gold)\.columns{_INDEX}"
    rf"|counts\.(?:train|validation|test)"
    rf"|checks\.(?:integrity|pii|contract(?:\.(?:cases|gold))?|source_references|split_coverage|case_gold_coverage)"
)
_ORDINAL = re.compile(r"([a-z]+)\[([0-9]+)\]")
_SLOT_LIMITS = {
    "sources": 100,
    "cases": 10000,
    "gold": 10000,
    "attributes": 64,
    "columns": 64,
    "keys": 1048576,
    "lines": 1048576,
}


def severity_for(code):
    return _SEVERITIES.get(code, "FAIL")


def review_order(code):
    rank = ("FAIL", "WARN", "INFO").index(severity_for(code))
    return rank, code == "CHECK_NOT_RUN", code


def checked_pii_counts(raw, counts, events=()):
    """Validate optional aggregates against complete rule totals and retained events."""
    codes = (CODES["pii"] - {"CHECK_NOT_RUN"}) & counts.keys()
    if type(raw) is not dict or raw.keys() != codes:
        return None
    clean = {}
    for code in sorted(codes):
        group = raw[code]
        kinds = {"KR_ACCOUNT"} if code == "PII_SUSPECTED" else KINDS
        if type(group) is not dict or not group or not group.keys() <= kinds:
            return None
        if any(type(n) is not int or not 0 < n <= counts[code] for n in group.values()):
            return None
        if sum(group.values()) != counts[code]:
            return None
        clean[code] = {kind: group[kind] for kind in sorted(kinds) if kind in group}
    shown = Counter((e["code"], e["kind"]) for e in events if e["code"] in codes)
    if any(n > clean[code].get(kind, 0) for (code, kind), n in shown.items()):
        return None
    return clean


def public_event(event):
    """Project a report event for HTML, even when its caller supplied the report."""
    if type(event) is not dict:
        return None
    gate, code, severity, kind, location = (
        event.get(key) for key in ("gate", "code", "severity", "kind", "location")
    )
    if not (
        type(gate) is str
        and type(code) is str
        and type(location) is str
        and gate in ("INTEGRITY", "PII", "CONTRACT")
        and code in CODES[gate.lower()]
        and len(location) <= 100
        and (
            _LOCATION.fullmatch(location)
            or (code == "MISSING_GOLD" and location == "gold")
        )
    ):
        return None
    if any(
        int(index) > _SLOT_LIMITS[slot] for slot, index in _ORDINAL.findall(location)
    ):
        return None
    if type(severity) is not str or severity != severity_for(code):
        return None
    if code.startswith("PII_") and (type(kind) is not str or kind not in KINDS):
        return None
    summary = f"[REDACTED:{kind}]" if code.startswith("PII_") else code
    return code, location, summary


class EventCollector:
    def __init__(self):
        self.counts = Counter()
        self._pii_counts = {}
        self.coverage = dict.fromkeys(GATES, True)
        self.failures = set()
        self._representatives = {}
        self._keys = []
        self._events = []

    def add(self, gate, code, location, *, severity="FAIL", kind=None, metrics=None):
        self.counts[code] += 1
        if gate == "pii" and kind is not None:
            if code not in self._pii_counts:
                self._pii_counts[code] = Counter()
            self._pii_counts[code][kind] += 1
        if severity == "FAIL" and code != "CHECK_NOT_RUN":
            self.failures.add(gate)
        coordinate = tuple(
            (1, int(part)) if part.isdecimal() else (0, part)
            for part in re.split(r"([0-9]+)", location)
        )
        key = (gate, code, coordinate, kind or "")
        group = (gate, code, kind)
        priority = (review_order(code), key)
        leader = self._representatives.get(group)
        if (
            leader
            and priority >= leader[0]
            and len(self._keys) + len(self._representatives) == DETAIL_LIMIT
            and priority >= self._keys[-1]
        ):
            return
        summary = f"[REDACTED:{kind}]" if kind is not None else code
        event = {
            "gate": gate.upper(),
            "code": code,
            "severity": severity,
            "location": location,
            "summary": summary,
        }
        if kind is not None:
            event["kind"] = kind
        if metrics is not None:
            event["metrics"] = metrics
        # Reserve the earliest coordinate of every policy group. Keep the best
        # remaining details in priority order, never buffering the full stream.
        if leader is None or priority < leader[0]:
            self._representatives[group] = (priority, event)
            if leader is None:
                self._trim()
                return
            priority, event = leader
        index = bisect_right(self._keys, priority)
        self._keys.insert(index, priority)
        self._events.insert(index, event)
        self._trim()

    def _trim(self):
        if len(self._events) + len(self._representatives) > DETAIL_LIMIT:
            self._keys.pop()
            self._events.pop()

    def incomplete(self, gate, location):
        self.coverage[gate] = False
        self.add(gate, "CHECK_NOT_RUN", location)

    def report(
        self, manifest_sha256=None, contract_sha256=None, *, include_pii_counts=False
    ):
        checks = {
            gate: {
                "status": "FAIL"
                if gate in self.failures
                else "PASS"
                if complete
                else "NOT_RUN",
                "coverage_complete": complete,
            }
            for gate, complete in self.coverage.items()
        }
        passed = all(check["status"] == "PASS" for check in checks.values())
        retained = list(self._representatives.values()) + list(
            zip(self._keys, self._events)
        )
        retained.sort(key=lambda item: item[0][1])
        result = {
            "schema_version": SCHEMA_VERSION,
            "status": "PASS" if passed else "BLOCK",
            "checks": checks,
            "events": [event for _, event in retained],
            "counts": dict(sorted(self.counts.items())),
            "omitted_events": self.counts.total() - len(retained),
            "manifest_sha256": manifest_sha256 if passed else None,
            "contract_sha256": contract_sha256 if passed else None,
            "policy_version": POLICY_VERSION,
        }
        if include_pii_counts:
            result["pii_counts"] = {
                code: dict(sorted(group.items()))
                for code, group in sorted(self._pii_counts.items())
            }
        return result
