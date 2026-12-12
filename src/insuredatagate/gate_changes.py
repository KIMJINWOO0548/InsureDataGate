"""Compare fresh v2 gate aggregates without matching rows or trusting saved reports."""

from pathlib import Path

from . import validator
from .report_v2 import CODES, GATES, review_order, severity_for

SCHEMA_VERSION = "insuredatagate.gate-comparison.v1"
_GATE = {
    code: gate
    for gate, codes in CODES.items()
    for code in codes
    if code != "CHECK_NOT_RUN"
}
_PROFILE_CHANGES = {
    "CONTRACT_COLUMN_ADDED",
    "CONTRACT_COLUMN_CHANGED",
    "CONTRACT_COLUMN_REMOVED",
    "CONTRACT_REQUIRED_ADDED",
    "CONTRACT_LOW_SAMPLE",
}
_NULL_RATES = {"CONTRACT_NULL_SPIKE", "CONTRACT_NULL_CAP"}


def _compare_rule(code, before, after, comparable, profile_changed):
    gate = _GATE.get(code)
    left = right = delta = None
    change = "WITHHELD"
    if gate in comparable and not (profile_changed and code in _NULL_RATES):
        left = before["counts"].get(code, 0)
        right = after["counts"].get(code, 0)
        delta = right - left
        if not left:
            change = "NEW"
        elif not right:
            change = "ABSENT"
        elif delta:
            change = "INCREASED" if delta > 0 else "DECREASED"
        else:
            change = "UNCHANGED"
    return {
        "gate": gate,
        "code": code,
        "severity": severity_for(code),
        "baseline": left,
        "candidate": right,
        "delta": delta,
        "change": change,
    }


def _priority(row):
    # Active failures first, including turnover hidden by unchanged totals.
    rank = {
        "NEW": 0,
        "INCREASED": 1,
        "UNCHANGED": 2,
        "DECREASED": 3,
        "WITHHELD": 4,
        "ABSENT": 5,
    }
    return (
        row["change"] == "ABSENT",
        review_order(row["code"])[0],
        rank[row["change"]],
        row["code"] == "CHECK_NOT_RUN",
        row["code"],
    )


def _result(before, after, reason=None):
    report = {
        "schema_version": SCHEMA_VERSION,
        "status": "BLOCK",
        "comparison": "UNAVAILABLE",
        "reason": reason,
        "baseline": before,
        "candidate": after,
        "rows": [],
    }
    if reason is not None:
        return report
    comparable = {
        gate
        for gate in GATES
        if all(side["checks"][gate]["coverage_complete"] for side in (before, after))
    }
    codes = before["counts"].keys() | after["counts"].keys()
    profile_changed = bool(codes & _PROFILE_CHANGES)
    rows = [
        _compare_rule(code, before, after, comparable, profile_changed)
        for code in codes
    ]
    report["rows"] = sorted(rows, key=_priority)
    if len(comparable) < len(GATES):
        report.update(comparison="PARTIAL", reason="INCOMPLETE_COVERAGE")
    elif any(row["change"] == "WITHHELD" for row in rows):
        report.update(comparison="PARTIAL", reason="PROFILE_CHANGED")
    else:
        report["comparison"] = "COMPLETE"
    if before["status"] == after["status"] == "PASS":
        report["status"] = "PASS"
    return report


def compare_gates(
    baseline: Path,
    candidate: Path,
    *,
    contract_path: Path,
    expected_contract_sha256: str,
) -> dict:
    """Check both releases under one pin, retaining no public identifiers or hashes."""
    sides = []
    inventories = []
    for manifest in (baseline, candidate):
        inventory = validator.ComparisonInputs()
        report, _ = validator._inspect_snapshot(
            manifest, contract_path, expected_contract_sha256, inventory
        )
        sides.append({key: report[key] for key in ("status", "checks", "counts")})
        inventories.append(inventory)
    try:
        for inventory in inventories:
            for item in inventory.files:
                validator._reread(item)
    except (ValueError, OSError):
        return _result(None, None, "SNAPSHOT_CHANGED")
    pinned = all(inventory.pinned for inventory in inventories)
    return _result(*sides, reason=None if pinned else "CONTRACT_UNVERIFIED")


def _public_side(side):
    if type(side) is not dict or set(side) != {"status", "counts", "checks"}:
        return None
    raw = side["counts"]
    checks = side["checks"]
    if type(raw) is not dict or type(checks) is not dict or set(checks) != set(GATES):
        return None
    counts = {
        key: raw[key]
        for key in _GATE.keys() | {"CHECK_NOT_RUN"}
        if type(raw.get(key)) is int and 0 < raw[key] <= 1_000_000_000
    }
    if len(counts) != len(raw) or sum(counts.values()) > 1_000_000_000:
        return None
    verified = {}
    for gate in GATES:
        item = checks[gate]
        if type(item) is not dict or type(item.get("coverage_complete")) is not bool:
            return None
        complete = item["coverage_complete"]
        failed = any(
            code != "CHECK_NOT_RUN" and severity_for(code) == "FAIL"
            for code in CODES[gate] & counts.keys()
        )
        state = "FAIL" if failed else "PASS" if complete else "NOT_RUN"
        verified[gate] = {"status": state, "coverage_complete": complete}
    incomplete = sum(not item["coverage_complete"] for item in verified.values())
    missed = counts.get("CHECK_NOT_RUN", 0)
    if incomplete > missed or (missed and not incomplete):
        return None
    status = (
        "PASS"
        if all(item["status"] == "PASS" for item in verified.values())
        else "BLOCK"
    )
    clean = {"status": status, "checks": verified, "counts": counts}
    return clean if clean == side else None


def project_comparison(report):
    """Rebuild public rows from bounded aggregates. Never render caller-supplied strings."""
    invalid = _result(None, None, "INVALID_REPORT")
    if type(report) is not dict:
        return invalid
    rows = report.get("rows")
    if type(rows) is not list or len(rows) > len(_GATE) + 1:
        return invalid
    for row in rows:
        if type(row) is not dict or any(
            row.get(key) is not None and type(row[key]) is not int
            for key in ("baseline", "candidate", "delta")
        ):
            return invalid
    if report.get("reason") == "SNAPSHOT_CHANGED":
        clean = _result(None, None, "SNAPSHOT_CHANGED")
    else:
        sides = [_public_side(report.get(key)) for key in ("baseline", "candidate")]
        if None in sides:
            return invalid
        unverified = report.get("reason") == "CONTRACT_UNVERIFIED"
        clean = _result(*sides, reason="CONTRACT_UNVERIFIED" if unverified else None)
    return clean if clean == report else invalid
