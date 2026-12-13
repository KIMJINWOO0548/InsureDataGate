"""Command line validation and gold-free model input export."""

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .comparison import compare, review
from .duplicate_review import review_duplicates
from .fact_review import PROFILE, review_facts
from .gate_changes import compare_gates, rule_totals
from .report_v2 import SCHEMA_VERSION as REPORT_V2
from .report_v2 import review_order, severity_for
from .reporting import render_html
from .rights_review import PURPOSES, review_rights
from .validator import (
    UnsupportedV2Error,
    inspect_snapshot,
    local_v2_path,
    read_snapshot,
    read_v2_snapshot,
    require_v1,
    safe_read,
    strict_json,
    verify,
)


class SafeArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        super().error("invalid command line; see --help")


def _write_new(path: Path, content: str) -> None:
    # On Windows, exclusive open can follow a dangling file symlink. Refuse
    # every existing directory entry without following it before creation.
    try:
        path.lstat()
    except FileNotFoundError:
        pass
    else:
        raise FileExistsError("Output entry already exists")
    created = False
    try:
        with path.open("x", encoding="utf-8", newline="\n") as output:
            created = True
            output.write(content)
    except BaseException:
        if created:
            path.unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = SafeArgumentParser(
        prog="insuredatagate", description="Check a synthetic insurance AI dataset offline."
    )
    parser.add_argument("--version", action="version", version=f"InsureDataGate {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="Validate and report PASS or BLOCK")
    check.add_argument("manifest", type=Path)
    comparison = commands.add_parser("compare", help="Compare two verified dataset releases")
    comparison.add_argument("baseline", type=Path)
    comparison.add_argument("candidate", type=Path)
    changes = commands.add_parser("compare-gates", help="Recheck two v2 releases under one pinned contract")
    changes.add_argument("baseline", type=Path)
    changes.add_argument("candidate", type=Path)
    changes.add_argument("--contract", required=True, type=Path)
    changes.add_argument("--contract-sha256", required=True)
    for command in (check, changes):
        command.add_argument("--pii-breakdown", action="store_true",
                             help="Include per-rule and per-kind totals in v2 JSON")
    workspace = commands.add_parser("review", help="Review grouped case changes and verified source references")
    workspace.add_argument("baseline", type=Path)
    workspace.add_argument("candidate", type=Path)
    duplicates = commands.add_parser("review-duplicates", help="Review duplicate and similar inputs in a checked snapshot")
    duplicates.add_argument("manifest", type=Path)
    for command in (check, comparison, workspace, duplicates, changes):
        command.add_argument("--json", action="store_true", help="Print the JSON report")
        formats = command.add_mutually_exclusive_group()
        formats.add_argument("--report", type=Path, help="Create a new JSON report file")
        formats.add_argument("--html", type=Path, help="Create an offline HTML review")
    facts = commands.add_parser("review-facts", help="Review bounded disclosure annotation support")
    facts.add_argument("manifest", type=Path)
    facts.add_argument("--profile", required=True, choices=(PROFILE,))
    facts.add_argument("--json", action="store_true", help="Print the JSON report")
    facts.add_argument("--report", type=Path, help="Create a new JSON report file")
    rights = commands.add_parser("review-rights", help="Review source rights declarations for a checked snapshot")
    rights.add_argument("manifest", type=Path)
    rights.add_argument("--records", type=Path, required=True)
    rights.add_argument("--purpose", choices=PURPOSES, required=True)
    rights.add_argument("--json", action="store_true", help="Print the JSON report")
    rights.add_argument("--report", type=Path, help="Create a new JSON report file")
    export = commands.add_parser("export-inputs", help="Export validated inputs without gold")
    export.add_argument("manifest", type=Path)
    export.add_argument("--output", type=Path, required=True)
    export.add_argument("--expected-manifest-sha256", help="Require this checked manifest revision")
    for command in (check, export):
        command.add_argument("--contract", type=Path, help="Read the independently selected v2 contract")
        command.add_argument("--contract-sha256", help="Require this v2 contract revision")
    index = commands.add_parser("release-index", help="Create a redacted checked-snapshot lineage index")
    index.add_argument("manifest", type=Path)
    index.add_argument("--output", type=Path, required=True)
    index_check = commands.add_parser("verify-index", help="Compare a saved index with the current checked snapshot")
    index_check.add_argument("manifest", type=Path)
    index_check.add_argument("index", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "compare-gates":
            return _compare_gates(args)
        context = None
        if args.command == "review-rights":
            report = review_rights(args.manifest, args.records, args.purpose)
            complete = report["status"] == "COMPLETE"
            serialized = json.dumps(report, ensure_ascii=True, indent=2) + "\n"
            if complete and args.report is not None:
                _write_new(args.report, serialized)
            if args.json:
                print(serialized, end="")
            elif not complete:
                print(f"UNAVAILABLE: {report['reason']}")
            else:
                counts = report["counts"]
                print(f"COMPLETE: {args.purpose}; local snapshot checks passed; rights are reviewer declarations.")
                print(f"  {counts['declared_support']} support; {counts['declared_restriction']} restricted; "
                      f"{counts['manual_review_required']} manual review required")
                for source in report["sources"]:
                    evidence = source["evidence"]
                    reference = (f"{evidence['document_id']} version {evidence['version']} section {evidence['section']}"
                                 if evidence is not None else source["reason"])
                    print(f"  {source['source_id']}: {source['state']} ({reference})")
            return 0 if complete else 1
        if args.command in ("compare", "review"):
            report = (review if args.command == "review" else compare)(args.baseline, args.candidate)
        elif args.command == "review-facts":
            report = review_facts(args.manifest)
        elif args.command == "review-duplicates":
            report = review_duplicates(args.manifest)
        elif args.command in ("check", "export-inputs") and (
            args.contract is not None or args.contract_sha256 is not None
            or (args.command == "check" and args.pii_breakdown)
        ):
            report, context = inspect_snapshot(args.manifest, contract_path=args.contract,
                                               expected_contract_sha256=args.contract_sha256,
                                               include_pii_counts=args.command == "check")
        else:
            report = verify(args.manifest)

        if args.command in ("release-index", "verify-index"):
            require_v1(report)
        if report.get("schema_version") == REPORT_V2 and any(
            output is not None and not local_v2_path(output)
            for output in (getattr(args, name, None) for name in ("report", "html", "output"))
        ):
            raise OSError("Local output path required")

        if args.command == "review-facts":
            serialized = json.dumps(report, ensure_ascii=True, indent=2) + "\n"
            if args.report is not None:
                _write_new(args.report, serialized)
            if args.json:
                print(serialized, end="")
            else:
                count = sum(len(case["fields"]) for case in report["cases"])
                print(f"{report['status']}: {len(report['cases'])} cases; {count} asserted fields; {PROFILE}")
            return 0 if report["status"] == "SUPPORTED" else 1
        if args.command in ("check", "compare", "review", "review-duplicates"):
            public = report
            if args.command == "check" and not args.pii_breakdown and "pii_counts" in report:
                public = {k: v for k, v in report.items() if k != "pii_counts"}
            serialized = json.dumps(public, ensure_ascii=False, indent=2) + "\n"
            if args.report is not None:
                _write_new(args.report, serialized)
            if args.html is not None:
                _write_new(args.html, render_html(report))
            if args.json:
                print(json.dumps(public, ensure_ascii=True, indent=2))
            elif report.get("schema_version") == REPORT_V2:
                print(f"{report['status']}: {sum(report['counts'].values())} event(s), "
                      f"{report['omitted_events']} omitted")
                for code in sorted(report["counts"], key=review_order):
                    print(f"  {severity_for(code)} {code} ({report['counts'][code]})")
                    for kind, total in report.get("pii_counts", {}).get(code, {}).items():
                        shown = sum(event["code"] == code and event.get("kind") == kind
                                    for event in report["events"])
                        print(f"    {kind}: {total} total, {shown} shown, {total - shown} omitted")
                    for event in report["events"]:
                        if event["code"] == code:
                            detail = " " + event["summary"] if "kind" in event else ""
                            print(f"    {event['location']}{detail}")
            elif args.command == "review-duplicates":
                if report["reason"]:
                    print(f"{report['status']}: {report['reason']}")
                else:
                    counts = report["counts"]
                    print(f"COMPLETE: {counts['exact_groups']} exact group(s); {counts['near_pairs']} near pair(s)")
            elif args.command in ("compare", "review"):
                change = {True: "changed", False: "unchanged", None: "unavailable"}[report["content_changed"]]
                review_state = "required" if report["review_required"] else "not indicated"
                print(f"{report['status']}: content {change}; change review {review_state}")
                for issue in report["issues"]:
                    print(f"  {issue['code']} at {issue['location']}: {issue['message']}")
            else:
                print(f"{report['status']}: {report['counts']['cases']} cases; {len(report['issues'])} issue(s)")
                for issue in report["issues"]:
                    print(f"  {issue['code']} at {issue['location']}: {issue['message']}")
            return 0 if report["status"] in ("PASS", "COMPLETE") else 1

        if report["status"] != "PASS":
            print("BLOCK: validation failed; no release output created.", file=sys.stderr)
            return 1
        if (args.command == "export-inputs" and args.expected_manifest_sha256 is not None
                and report["manifest_sha256"] != args.expected_manifest_sha256):
            print("BLOCK: the manifest revision changed; recheck before export.", file=sys.stderr)
            return 1
        try:
            if report.get("schema_version") == REPORT_V2:
                if context is None:
                    raise ValueError("SNAPSHOT_CHANGED")
                rows = read_v2_snapshot(context)
            else:
                snapshot = read_snapshot(args.manifest, report)
                rows = snapshot["cases"]
        except (ValueError, OSError):
            code = "SNAPSHOT_CHANGED: " if report.get("schema_version") == REPORT_V2 else ""
            print(f"BLOCK: {code}dataset changed or became unreadable; recheck before export.", file=sys.stderr)
            return 1
        if args.command in ("release-index", "verify-index"):
            index = {
                "schema_version": "insuredatagate.release-index.v1",
                "dataset_id": report["dataset_id"],
                "version": report["version"],
                "manifest_sha256": report["manifest_sha256"],
                "files": sorted(report["files"], key=lambda item: item["path"]),
                "counts": report["counts"],
                "sources": sorted(({
                    key: source[key] for key in ("source_id", "path", "sha256", "license", "status")
                } for source in snapshot["manifest"]["sources"]), key=lambda item: item["source_id"]),
                "lineage": sorted(({
                    "case_id": row["case_id"], "group_id": row["group_id"],
                    "split": row["split"], "source_ids": sorted(row["source_ids"]),
                } for row in rows), key=lambda item: item["case_id"]),
                "assurance": {
                    "snapshot": "LOCAL_CHECKS_PASSED",
                    "rights": "DECLARATIONS_ONLY",
                    "reviewer_identity": "NOT_AUTHENTICATED",
                    "semantic_leakage": "NOT_CHECKED",
                },
            }
            if args.command == "verify-index":
                try:
                    saved = strict_json(safe_read(args.index, 64 * 1024 * 1024))
                    # Canonical serialization preserves numeric types (unlike
                    # Python equality, where True == 1 == 1.0).
                    matches = json.dumps(saved, sort_keys=True) == json.dumps(index, sort_keys=True)
                except ValueError:
                    matches = False
                if not matches:
                    print("BLOCK: index is unreadable, invalid or does not match the current checked snapshot.", file=sys.stderr)
                    return 1
                print("PASS: index matches the current checked snapshot; no approval certification.")
                return 0
            _write_new(args.output, json.dumps(index, ensure_ascii=True, indent=2) + "\n")
            print("Created checked-snapshot release index.", file=sys.stderr)
            return 0
        content = "".join(
            json.dumps({key: row[key] for key in ("case_id", "input", "source_ids")}, ensure_ascii=False) + "\n"
            for row in rows
        )
        _write_new(args.output, content)
        print(f"Exported {len(rows)} validated model inputs.", file=sys.stderr)
        return 0
    except UnsupportedV2Error:
        print("V2_COMMAND_UNSUPPORTED", file=sys.stderr)
        return 1
    except OSError:
        print("Output error: choose a new file in an existing writable directory.", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130


def _print_movement(label, row):
    values = (
        ""
        if row["delta"] is None
        else (f"  {row['baseline']} -> {row['candidate']} ({row['delta']:+d})")
    )
    print(f"  {label}  {row['change']}{values}")


def _compare_gates(args):
    target = args.report or args.html
    if target is not None and not local_v2_path(target):
        raise OSError("Local output path required")
    result = compare_gates(
        args.baseline,
        args.candidate,
        contract_path=args.contract,
        expected_contract_sha256=args.contract_sha256,
        include_pii_counts=True,
    )
    if args.html is not None:
        _write_new(args.html, render_html(result))
    if args.json or args.report is not None:
        public = result if args.pii_breakdown else rule_totals(result)
        serialized = json.dumps(public, indent=2, ensure_ascii=True) + "\n"
        if args.report is not None:
            _write_new(args.report, serialized)
        if args.json:
            print(serialized, end="")
    if not args.json:
        print(f"{result['status']}  {result['comparison']}")
        if result["reason"]:
            print(result["reason"])
        for name in ("baseline", "candidate"):
            side = result[name]
            if side is not None:
                print(f"  {name} {side['status']}")
        for row in result["rows"]:
            _print_movement(row["code"], row)
            for kind in row.get("kinds", ()):
                _print_movement("  " + kind["kind"], kind)
    return 0 if result["status"] == "PASS" else 1
