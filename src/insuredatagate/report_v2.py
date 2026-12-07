"""Construct a public v2 report from generated coordinates and fixed codes."""

from bisect import bisect_right
from collections import Counter
import re


SCHEMA_VERSION = "insuredatagate.report.v2"
POLICY_VERSION = "insuredatagate.policy.v1"
GATES = ("integrity", "pii", "contract")
DETAIL_LIMIT = 200


class EventCollector:
    def __init__(self):
        self.counts = Counter()
        self.coverage = dict.fromkeys(GATES, True)
        self.failures = set()
        self._keys = []
        self._events = []

    def add(self, gate, code, location, *, severity="FAIL", kind=None, metrics=None):
        self.counts[code] += 1
        if severity == "FAIL" and code != "CHECK_NOT_RUN":
            self.failures.add(gate)
        coordinate = tuple((1, int(part)) if part.isdecimal() else (0, part)
                           for part in re.split(r"([0-9]+)", location))
        key = (gate, code, coordinate, kind or "")
        index = bisect_right(self._keys, key)
        if index >= DETAIL_LIMIT:
            return
        summary = f"[REDACTED:{kind}]" if kind is not None else code
        event = {"gate": gate.upper(), "code": code, "severity": severity,
                 "location": location, "summary": summary}
        if kind is not None:
            event["kind"] = kind
        if metrics is not None:
            event["metrics"] = metrics
        self._keys.insert(index, key)
        self._events.insert(index, event)
        if len(self._events) > DETAIL_LIMIT:
            self._keys.pop()
            self._events.pop()

    def incomplete(self, gate, location):
        self.coverage[gate] = False
        self.add(gate, "CHECK_NOT_RUN", location)

    def report(self, manifest_sha256=None, contract_sha256=None):
        checks = {
            gate: {"status": "FAIL" if gate in self.failures else "PASS" if complete else "NOT_RUN",
                   "coverage_complete": complete}
            for gate, complete in self.coverage.items()
        }
        passed = all(check["status"] == "PASS" for check in checks.values())
        return {
            "schema_version": SCHEMA_VERSION,
            "status": "PASS" if passed else "BLOCK",
            "checks": checks,
            "events": list(self._events),
            "counts": dict(sorted(self.counts.items())),
            "omitted_events": self.counts.total() - len(self._events),
            "manifest_sha256": manifest_sha256 if passed else None,
            "contract_sha256": contract_sha256 if passed else None,
            "policy_version": POLICY_VERSION,
        }
