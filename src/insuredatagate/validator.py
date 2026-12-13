"""Offline validation for the synthetic dataset manifest v1 contract."""

import hashlib
import json
import math
import os
import re
import stat
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .data_contract import (
    ContractError,
    JsonNumber,
    check_contract,
    parse_columns,
    parse_contract,
    pii_kind_for_column,
)
from .pii import iter_findings
from .report_v2 import SCHEMA_VERSION as REPORT_V2
from .report_v2 import EventCollector

SMALL_LIMIT = 1024 * 1024
RECORD_LIMIT = 10 * SMALL_LIMIT
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
SPLITS = ("train", "validation", "test")
MANIFEST_V2 = "insuredatagate.manifest.v2"


class UnsupportedV2Error(ValueError):
    def __init__(self):
        super().__init__("V2_COMMAND_UNSUPPORTED")


def require_v1(report):
    if report.get("schema_version") == REPORT_V2:
        raise UnsupportedV2Error()
    return report


@dataclass(frozen=True)
class ObservedFile:
    path: Path
    sha256: str
    size: int
    limit: int


@dataclass(frozen=True)
class V2Snapshot:
    files: tuple[ObservedFile, ...]
    cases: Path


@dataclass
class ComparisonInputs:
    """Private reread inventory. A failed contract can still have observed files."""

    files: list[ObservedFile] = field(default_factory=list)
    pinned: bool = False

    def remember(self, path, raw):
        self.files.append(ObservedFile(path.absolute(), hashlib.sha256(raw).hexdigest(),
                                       len(raw), len(raw)))


def _unicode_valid(value):
    if isinstance(value, str):
        return not any(0xD800 <= ord(char) <= 0xDFFF for char in value)
    if isinstance(value, list):
        return all(_unicode_valid(item) for item in value)
    if isinstance(value, dict):
        return all(_unicode_valid(key) and _unicode_valid(item) for key, item in value.items())
    return not isinstance(value, float) or math.isfinite(value)


def strict_json(raw: bytes, *, capture_numbers=False):
    """Parse UTF-8 JSON without duplicate keys, BOMs, nonfinite values or surrogates."""
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result

    def constant(_value):
        raise ValueError("Nonfinite JSON value")

    def number(lexeme, integer):
        exponent = lexeme.lower().partition("e")[2]
        if len(lexeme) > 128 or (exponent and abs(int(exponent)) > 10000):
            raise ValueError("JSON number exceeds bounds")
        return JsonNumber(lexeme, integer)

    def check_depth(value, depth):
        if depth > 32:
            raise ValueError("JSON nesting exceeds bounds")
        if type(value) is dict:
            for child in value.values():
                check_depth(child, depth + 1)
        elif type(value) is list:
            for child in value:
                check_depth(child, depth + 1)

    try:
        hooks = {"parse_int": lambda text: number(text, True),
                 "parse_float": lambda text: number(text, False)} if capture_numbers else {}
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant, **hooks)
        if capture_numbers:
            check_depth(value, 1)
        if not _unicode_valid(value):
            raise ValueError("Invalid JSON text")
        return value
    except (UnicodeError, ValueError, RecursionError):
        raise ValueError("Invalid JSON") from None


def portable_path(value) -> bool:
    """Whether a reference uses the contract's portable relative path syntax."""
    return (
        type(value) is str
        and bool(value)
        and _unicode_valid(value)
        and not any(char in value for char in '\\:<>"|?*')
        and not any(ord(char) < 32 or ord(char) == 127 for char in value)
        and all(
            part not in ("", ".", "..")
            and not part.endswith((".", " "))
            and part.split(".", 1)[0].rstrip(" ").upper() not in (
                {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
                | {f"{prefix}{digit}" for prefix in ("COM", "LPT")
                   for digit in "123456789¹²³"}
            )
            for part in value.split("/")
        )
    )


def safe_read(path: Path, max_bytes: int) -> bytes:
    """Read a bounded regular file, rejecting symlink/reparse components and errors.

    Callers confine declared paths to their dataset root before calling this helper.
    Concurrent replacement and hardlinks are outside the contract's threat model.
    """
    try:
        # Preserve '..' until components are checked so it cannot hide a link.
        path = Path(path)
        absolute = path if path.is_absolute() else Path.cwd() / path
        for component in (*reversed(absolute.parents), absolute):
            info = component.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise ValueError("Unsafe file")
        if not stat.S_ISREG(info.st_mode) or info.st_size > max_bytes:
            raise ValueError("Invalid file size or type")
        with absolute.open("rb") as handle:
            raw = handle.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raise ValueError("File too large")
        return raw
    except (OSError, ValueError, RuntimeError):
        raise ValueError("File cannot be safely read") from None


def _text(value, maximum=128):
    return type(value) is str and 1 <= len(value) <= maximum and bool(value.strip())


def _id(value):
    return type(value) is str and ID.fullmatch(value) is not None


def _keys(value, fields, *, ignore_attributes=False):
    if type(value) is not dict:
        return False
    keys = set(value)
    if ignore_attributes:
        keys.discard("attributes")
    return keys == set(fields.split())


def _jsonl_lines(raw: bytes) -> list[bytes]:
    lines = raw.split(b"\n")
    if lines[-1:] == [b""]:
        lines.pop()
    return lines


def read_snapshot(manifest_path: Path, report: dict) -> dict:
    """Reread a verified v1 PASS report's bytes and observed input context.

    shortcut: checked rereads are not atomic filesystem snapshots; use immutable
    storage if hostile concurrent replacement becomes a requirement.
    """
    try:
        if (not _keys(report, "schema_version status dataset_id version manifest_sha256 files counts issues")
                or report["schema_version"] != "insuredatagate.report.v1"
                or report["status"] != "PASS"
                or type(report["issues"]) is not list or report["issues"]):
            raise ValueError("A verified report is required")
        count_fields = ("sources", "cases", "gold", *SPLITS)
        if (not _keys(report["counts"], " ".join(count_fields))
                or any(type(value) is not int or value < 0 for value in report["counts"].values())):
            raise ValueError("Invalid observed counts")
        path = Path(manifest_path)
        raw = safe_read(path, SMALL_LIMIT)
        if hashlib.sha256(raw).hexdigest() != report["manifest_sha256"]:
            raise ValueError("Manifest changed")
        manifest = strict_json(raw)
        if (manifest["schema_version"] != "insuredatagate.manifest.v1"
                or manifest["dataset_id"] != report["dataset_id"]
                or manifest["version"] != report["version"]):
            raise ValueError("Manifest context changed")
        if type(report["files"]) is not list:
            raise ValueError("Invalid file inventory")
        observed = {}
        for item in report["files"]:
            if (not _keys(item, "path sha256 bytes") or not portable_path(item["path"])
                    or type(item["bytes"]) is not int or item["bytes"] < 0
                    or item["path"] in observed):
                raise ValueError("Invalid file inventory")
            observed[item["path"]] = item
        refs = [(source, SMALL_LIMIT, "source") for source in manifest["sources"]]
        refs += [(manifest[role], RECORD_LIMIT, role) for role in ("cases", "gold")]
        if set(observed) != {ref["path"] for ref, _, _ in refs}:
            raise ValueError("File set changed")
        result = {"manifest": manifest}
        for ref, limit, role in refs:
            if not portable_path(ref["path"]):
                raise ValueError("Invalid path")
            content = safe_read(path.parent / ref["path"], limit)
            digest = hashlib.sha256(content).hexdigest()
            item = observed[ref["path"]]
            if digest != ref["sha256"] or digest != item["sha256"] or len(content) != item["bytes"]:
                raise ValueError("Referenced file changed")
            if role != "source":
                result[role] = [strict_json(line) for line in _jsonl_lines(content)]
        counts = {"sources": len(manifest["sources"]), "cases": len(result["cases"]),
                  "gold": len(result["gold"]), **{split: 0 for split in SPLITS}}
        for case in result["cases"]:
            counts[case["split"]] += 1
        if counts != report["counts"]:
            raise ValueError("Observed counts changed")
        return result
    except (KeyError, TypeError, ValueError, OSError, RuntimeError):
        raise ValueError("Verified dataset snapshot changed or became unreadable") from None


def _normalize_input(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def verify(manifest_path: Path, *, contract_path: Path | None = None,
           expected_contract_sha256: str | None = None, include_pii_counts: bool = False) -> dict:
    """Return a deterministic, redacted report; never modify dataset files."""
    return inspect_snapshot(manifest_path, contract_path=contract_path,
                            expected_contract_sha256=expected_contract_sha256,
                            include_pii_counts=include_pii_counts)[0]


def inspect_snapshot(manifest_path: Path, *, contract_path: Path | None = None,
                     expected_contract_sha256: str | None = None,
                     include_pii_counts: bool = False) -> tuple[dict, V2Snapshot | None]:
    return _inspect_snapshot(manifest_path, contract_path, expected_contract_sha256,
                             include_pii_counts=include_pii_counts)


def _inspect_snapshot(manifest_path, contract_path, expected_contract_sha256, observed=None, *,
                      include_pii_counts=False):
    explicit_v2 = (include_pii_counts or observed is not None or contract_path is not None
                   or expected_contract_sha256 is not None)
    raw = None
    manifest = None
    error = None
    try:
        manifest_path = Path(manifest_path)
        if explicit_v2 and not local_v2_path(manifest_path):
            raise ValueError("Local path required")
        raw = safe_read(manifest_path, SMALL_LIMIT)
        manifest = strict_json(raw, capture_numbers=explicit_v2)
    except (ValueError, TypeError):
        error = "FILE_READ" if raw is None else "INVALID_JSON"
    if explicit_v2 or (type(manifest) is dict and manifest.get("schema_version") == MANIFEST_V2):
        return _inspect_v2(manifest_path, raw, manifest, error, contract_path,
                           expected_contract_sha256, observed, include_pii_counts)
    return _verify_loaded(manifest_path, raw, manifest, error), None


def local_v2_path(path):
    if os.name != "nt":
        return True
    return not str(path.absolute()).startswith(("\\\\", "//"))


def _inspect_v2(manifest_path, raw, manifest, error, contract_path, expected_contract_sha256,
                observed, include_pii_counts):
    events = EventCollector()
    if observed is not None and raw is not None:
        observed.remember(manifest_path, raw)
    rows = {}
    columns = None
    baseline = None
    core = None
    contract_file = None
    if type(manifest) is dict:
        _scan_manifest(events, manifest)
    elif error is None:
        _scan_value(events, manifest, "manifest")
    if error:
        events.add("integrity", error, "manifest")
        events.incomplete("integrity", "checks.integrity")
    elif type(manifest) is not dict or manifest.get("schema_version") != MANIFEST_V2:
        events.add("integrity", "V2_MANIFEST_REQUIRED", "manifest")
    elif contract_path is not None and expected_contract_sha256 is not None:
        def scan_source(location, source):
            prefix = location.removeprefix("manifest.")
            for index, line in enumerate(source.split("\n"), 1):
                _scan_value(events, line.removesuffix("\r"), f"{prefix}.lines[{index}]")

        core = _verify_loaded(manifest_path, raw, manifest, None, v2=True, observed_rows=rows,
                              observe_source=scan_source,
                              observe_invalid=lambda location, value: _scan_value(events, value, location))
        for issue in core["issues"]:
            if issue["code"] == "CHECK_NOT_RUN":
                events.incomplete("integrity", issue["location"])
            else:
                events.add("integrity", issue["code"], issue["location"])
        try:
            columns = parse_columns(manifest.get("columns"))
        except ContractError as exc:
            events.add("contract", exc.code, "manifest.columns")
    if contract_path is None or expected_contract_sha256 is None:
        events.add("contract", "CONTRACT_REQUIRED", "contract")
    elif type(expected_contract_sha256) is not str or SHA256.fullmatch(expected_contract_sha256) is None:
        events.add("contract", "CONTRACT_PIN_INVALID", "contract")
    elif core is not None:
        baseline, contract_file = _load_pinned_contract(manifest_path, manifest, core, contract_path,
                                                        expected_contract_sha256, events, observed)
    for role, records in rows.items():
        for line, row in records:
            _scan_row(events, manifest, baseline, role, line, row)
    unavailable_pii = {"FILE_READ", "HASH_MISMATCH", "INVALID_UTF8", "INVALID_JSONL", "RECORD_COUNT",
                       "DUPLICATE_ROLE", "UNSAFE_PATH"}
    if core is None or baseline is None or rows.keys() != {"cases", "gold"} or any(
        issue["code"] in unavailable_pii or
        (issue["code"] == "SCHEMA" and issue["location"].startswith("manifest"))
        for issue in core["issues"]
    ):
        events.incomplete("pii", "checks.pii")
    # A malformed manifest can stop before any rows are checked. A rejected
    # source can also prevent subsequent checks such as UTF-8 decoding.
    skipped = {"SCHEMA", "UNSAFE_PATH", "DUPLICATE_ROLE", "FILE_READ", "HASH_MISMATCH"}
    if not error and (core is None or any(
        issue["code"] in skipped and issue["location"].startswith("manifest")
        for issue in core["issues"]
    )):
        events.incomplete("integrity", "checks.integrity")
    invalid_tables = {
        issue["location"].partition("[")[0] for issue in core["issues"] if issue["code"] == "SCHEMA"
    } if core else set()
    complete_rows = {role: records for role, records in rows.items()
                     if role not in invalid_tables and len(records) == core["counts"][role]}
    check_contract(baseline, columns, complete_rows, events=events)
    report = events.report(core["manifest_sha256"] if core else None,
                           contract_file.sha256 if contract_file else None,
                           include_pii_counts=include_pii_counts)
    if observed is not None:
        observed.pinned = contract_file is not None
        if core:
            root = manifest_path.absolute().parent
            for item in core["files"]:
                observed.files.append(ObservedFile(root / item["path"], item["sha256"],
                                                   item["bytes"], item["bytes"]))
        return report, None
    if report["status"] != "PASS":
        return report, None
    manifest_path = manifest_path.absolute()
    root = manifest_path.parent
    cases = root / manifest["cases"]["path"]
    gold = root / manifest["gold"]["path"]
    files = [ObservedFile(manifest_path, core["manifest_sha256"], len(raw), SMALL_LIMIT), contract_file]
    for item in core["files"]:
        path = root / item["path"]
        limit = RECORD_LIMIT if path in (cases, gold) else SMALL_LIMIT
        files.append(ObservedFile(path, item["sha256"], item["bytes"], limit))
    return report, V2Snapshot(tuple(files), cases)


def _reread(observed: ObservedFile) -> bytes:
    raw = safe_read(observed.path, observed.limit)
    if len(raw) != observed.size or hashlib.sha256(raw).hexdigest() != observed.sha256:
        raise ValueError("SNAPSHOT_CHANGED")
    return raw


def read_v2_snapshot(context: V2Snapshot) -> list[dict]:
    """Export only cases from privately observed, consistently reread input bytes."""
    case_bytes = None
    for observed in context.files:
        raw = _reread(observed)
        if observed.path == context.cases:
            case_bytes = raw
    if case_bytes is None:
        raise ValueError("SNAPSHOT_CHANGED")
    return [strict_json(line, capture_numbers=True) for line in _jsonl_lines(case_bytes)]


def _load_pinned_contract(manifest_path, manifest, core, contract_path, expected_hash, events, observed):
    try:
        path = Path(contract_path)
        if not local_v2_path(path):
            raise ValueError("Local path required")
        raw = safe_read(path, SMALL_LIMIT)
        if observed is not None:
            observed.remember(path, raw)
        identity = os.path.normcase(str(path.resolve()))
        manifest_identity = os.path.normcase(str(manifest_path.resolve()))
        if identity == manifest_identity or any(
            identity == os.path.normcase(str((manifest_path.parent / item["path"]).resolve()))
            for item in core["files"]
        ):
            events.add("contract", "CONTRACT_ROLE_CONFLICT", "contract")
            return None, None
    except (TypeError, ValueError, OSError, RuntimeError):
        events.add("contract", "CONTRACT_READ", "contract")
        return None, None
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_hash:
        events.add("contract", "CONTRACT_PIN_MISMATCH", "contract")
        return None, None
    try:
        document = strict_json(raw, capture_numbers=True)
        _scan_value(events, document, "contract")
        baseline = parse_contract(document)
    except ValueError:
        events.add("contract", "CONTRACT_INVALID", "contract")
        return None, None
    if baseline.dataset_id != manifest.get("dataset_id"):
        events.add("contract", "CONTRACT_DATASET_MISMATCH", "contract")
        return None, None
    return baseline, ObservedFile(path.absolute(), digest, len(raw), SMALL_LIMIT)


def _scan_value(events, value, location, kind=None):
    if isinstance(value, str):
        for finding in iter_findings(value, kind=kind):
            events.add("pii", finding.code, location, severity=finding.severity, kind=finding.kind)
        return
    if kind is not None and value is not None:
        events.add("pii", "PII_MASK_INVALID", location, kind=kind)
    if isinstance(value, JsonNumber) and value.integer:
        _scan_value(events, value.lexeme, location)
    elif type(value) is dict:
        for key, child in value.items():
            _scan_value(events, key, location)
            _scan_value(events, child, location)
    elif type(value) is list:
        for child in value:
            _scan_value(events, child, location)


def _scan_fields(events, value, location, fields, *, skip=()):
    if type(value) is not dict:
        _scan_value(events, value, location)
        return
    for index, (key, child) in enumerate(sorted(value.items()), 1):
        if key in skip:
            continue
        if key not in fields:
            field_location = f"{location}.keys[{index}]" if index <= SMALL_LIMIT else location
            _scan_value(events, key, field_location)
        else:
            field_location = f"{location}.{key}"
        _scan_value(events, child, field_location)


def _scan_manifest(events, manifest):
    references = ("sources", "cases", "gold")
    _scan_fields(events, manifest, "manifest", {"schema_version", "dataset_id", "version", "synthetic", "columns"},
                 skip=references)
    for role in references:
        value = manifest.get(role)
        if role == "sources":
            if type(value) is not list:
                _scan_value(events, value, "manifest.sources")
                continue
            locations = ((f"manifest.sources[{index}]", item) for index, item in enumerate(value[:100], 1))
            for item in value[100:]:
                _scan_value(events, item, "manifest.sources")
        else:
            locations = ((f"manifest.{role}", value),)
        for location, ref in locations:
            fields = {"path", "sha256"}
            if role == "sources":
                fields.update({"source_id", "license", "status", "approved_by"})
            digest = ref.get("sha256") if type(ref) is dict else None
            skip = ("sha256",) if type(digest) is str and SHA256.fullmatch(digest) else ()
            _scan_fields(events, ref, location, fields, skip=skip)


def _scan_row(events, manifest, baseline, role, line, row):
    location = f"{role}[{line}]"
    fields = {"case_id", "group_id", "split", "source_ids", "input", "created_by"} if role == "cases" else {
        "case_id", "expected", "review_status", "reviewed_by"
    }
    _scan_fields(events, row, location, fields, skip=("attributes",))
    attributes = row.get("attributes")
    if type(attributes) is not dict:
        _scan_value(events, attributes, f"{location}.attributes")
        return
    declarations = manifest.get("columns")
    candidate = declarations.get(role) if type(declarations) is dict else None
    candidate = candidate if type(candidate) is dict else {}
    ordinals = {name: index for index, name in enumerate(sorted(candidate), 1)}
    previous = baseline.tables[role].columns if baseline is not None else {}
    for index, (key, value) in enumerate(sorted(attributes.items()), 1):
        ordinal = ordinals.get(key)
        if ordinal is not None and ordinal <= 64:
            slot = f"{location}.attributes[{ordinal}]"
        else:
            slot = f"{location}.keys[{index}]" if index <= SMALL_LIMIT else f"{location}.attributes"
        _scan_value(events, key, slot)
        declaration = candidate.get(key)
        requested = declaration.get("pii_kind") if type(declaration) is dict else None
        trusted = previous[key].spec.pii_kind if key in previous else None
        _scan_value(events, value, slot, kind=trusted or pii_kind_for_column(key, requested))


def _verify_loaded(manifest_path, raw, manifest, error, *, v2=False, observed_rows=None,
                   observe_source=None, observe_invalid=None):
    report = {
        "schema_version": "insuredatagate.report.v1",
        "status": "BLOCK",
        "dataset_id": None,
        "version": None,
        "manifest_sha256": None,
        "files": [],
        "counts": {key: 0 for key in ("sources", "cases", "gold", *SPLITS)},
        "issues": [],
    }

    def issue(code, location, message):
        report["issues"].append({"code": code, "location": location, "message": message})

    def finish():
        report["files"].sort(key=lambda item: item["path"])
        report["issues"].sort(key=lambda item: (item["code"], item["location"], item["message"]))
        report["status"] = "BLOCK" if report["issues"] else "PASS"
        return report

    if raw is None:
        issue("FILE_READ", "manifest", "Manifest cannot be safely read within its size limit.")
        return finish()
    report["manifest_sha256"] = hashlib.sha256(raw).hexdigest()
    if error:
        issue("INVALID_JSON", "manifest", "Manifest must be strict UTF-8 JSON.")
        return finish()
    if type(manifest) is dict:
        if _id(manifest.get("dataset_id")):
            report["dataset_id"] = manifest["dataset_id"]
        if _text(manifest.get("version")):
            report["version"] = manifest["version"]
    extension = " columns" if v2 else ""
    version = MANIFEST_V2 if v2 else "insuredatagate.manifest.v1"
    if not _keys(manifest, "schema_version dataset_id version synthetic sources cases gold" + extension):
        issue("SCHEMA", "manifest", "Manifest fields must match schema v1 exactly.")
        return finish()
    if (manifest["schema_version"] != version
            or not _id(manifest["dataset_id"]) or not _text(manifest["version"])
            or manifest["synthetic"] is not True):
        issue("SCHEMA", "manifest", "Manifest requires valid metadata and synthetic true.")
    sources = manifest["sources"]
    if type(sources) is not list or not 1 <= len(sources) <= 100:
        issue("SCHEMA", "manifest.sources", "Provide between one and 100 sources.")
        return finish()
    report["counts"]["sources"] = len(sources)
    refs = []
    source_ids = set()
    sources_complete = True
    for index, source in enumerate(sources, 1):
        location = f"manifest.sources[{index}]"
        if not _keys(source, "source_id path sha256 license status approved_by"):
            sources_complete = False
            issue("SCHEMA", location, "Source fields must match schema v1 exactly.")
            continue
        if not _id(source["source_id"]) or not _text(source["license"]) or not _text(source["approved_by"]):
            issue("SCHEMA", location, "Source IDs and rights declarations must be valid text.")
        if _id(source["source_id"]):
            if source["source_id"] in source_ids:
                issue("DUPLICATE_SOURCE", location, "Source IDs must be unique.")
            source_ids.add(source["source_id"])
        else:
            sources_complete = False
        if source["status"] != "APPROVED":
            issue("SOURCE_APPROVAL", location, "Source must declare APPROVED status.")
        refs.append((location, source, SMALL_LIMIT, "source"))
    for role in ("cases", "gold"):
        ref = manifest[role]
        if not _keys(ref, "path sha256"):
            issue("SCHEMA", f"manifest.{role}", "File references require exactly path and sha256.")
        else:
            refs.append((f"manifest.{role}", ref, RECORD_LIMIT, role))

    root = manifest_path.absolute().parent.resolve()
    used = {os.path.normcase(str(manifest_path.resolve()))}
    records = {}
    for location, ref, limit, role in refs:
        if not portable_path(ref["path"]):
            issue("UNSAFE_PATH", location, "File path must be a portable relative path.")
            continue
        if type(ref["sha256"]) is not str or SHA256.fullmatch(ref["sha256"]) is None:
            issue("SCHEMA", location, "SHA-256 must be 64 lowercase hexadecimal characters.")
            continue
        path = root.joinpath(*ref["path"].split("/"))
        try:
            # Read checks every component before resolving; resolution also enforces confinement.
            file_raw = safe_read(path, limit)
            resolved = path.resolve()
            if not resolved.is_relative_to(root):
                raise ValueError("Outside root")
            identity = os.path.normcase(str(resolved))
            if identity in used:
                issue("DUPLICATE_ROLE", location, "A file may occupy only one manifest role.")
                continue
            used.add(identity)
        except (ValueError, OSError, RuntimeError):
            issue("FILE_READ", location, "Declared file cannot be safely read within its size limit.")
            continue
        digest = hashlib.sha256(file_raw).hexdigest()
        report["files"].append({"path": ref["path"], "sha256": digest, "bytes": len(file_raw)})
        if digest != ref["sha256"]:
            issue("HASH_MISMATCH", location, "Declared SHA-256 does not match file bytes.")
            if v2:
                continue
        if role == "source":
            try:
                text = file_raw.decode("utf-8")
                if text.startswith("\ufeff") or not _unicode_valid(text):
                    raise ValueError("Invalid text")
                if observe_source is not None:
                    observe_source(location, text)
            except (UnicodeError, ValueError):
                issue("INVALID_UTF8", location, "Source must contain UTF-8 text without a BOM.")
            continue
        lines = _jsonl_lines(file_raw)
        if not 1 <= len(lines) <= 10000:
            issue("RECORD_COUNT", location, "JSONL requires between one and 10000 records.")
            continue
        rows = []
        for index, line in enumerate(lines, 1):
            try:
                row = strict_json(line, capture_numbers=v2)
                if type(row) is not dict:
                    if observe_invalid is not None:
                        observe_invalid(f"{role}[{index}]", row)
                    raise ValueError("Object required")
                rows.append((index, row))
            except ValueError:
                issue("INVALID_JSONL", f"{role}[{index}]", "Each line must be one strict UTF-8 JSON object.")
        report["counts"][role] = len(lines)
        records[role] = rows
        if observed_rows is not None:
            observed_rows[role] = rows

    if not sources_complete:
        issue("CHECK_NOT_RUN", "checks.source_references",
              "Unknown source references were not checked because source declarations are incomplete or invalid.")
    cases_complete = "cases" in records and len(records["cases"]) == report["counts"]["cases"]
    gold_complete = "gold" in records and len(records["gold"]) == report["counts"]["gold"]
    cases = {}
    creators_by_case = {}
    groups = {}
    inputs = {}
    for index, case in records.get("cases", []):
        location = f"cases[{index}]"
        if not _keys(case, "case_id group_id split source_ids input created_by", ignore_attributes=v2):
            cases_complete = False
            issue("SCHEMA", location, "Case fields must match schema v1 exactly.")
            continue
        ids = case["source_ids"]
        if (not _id(case["case_id"]) or not _id(case["group_id"])
                or type(case["split"]) is not str or case["split"] not in SPLITS
                or not _text(case["input"], 10000) or not _text(case["created_by"])
                or type(ids) is not list or not ids or not all(_id(item) for item in ids)):
            cases_complete = False
            issue("SCHEMA", location, "Case fields have invalid types or values.")
            continue
        if len(set(ids)) != len(ids) or (sources_complete and not set(ids) <= source_ids):
            issue("SOURCE_REFERENCE", location, "Case source IDs must be unique known sources.")
        if case["case_id"] in cases:
            issue("DUPLICATE_CASE", location, "Case IDs must be unique.")
        else:
            cases[case["case_id"]] = location
        creators_by_case.setdefault(case["case_id"], set()).add(case["created_by"].strip().casefold())
        split = case["split"]
        report["counts"][split] += 1
        normalized = _normalize_input(case["input"])
        for seen, key, code in ((groups, case["group_id"], "GROUP_LEAKAGE"), (inputs, normalized, "INPUT_LEAKAGE")):
            if key in seen and seen[key] != split:
                issue(code, location, "Related cases must remain in one split.")
            else:
                seen[key] = split
    for split in SPLITS:
        if cases_complete and not report["counts"][split]:
            issue("EMPTY_SPLIT", f"counts.{split}", "Every split requires at least one case.")
    if not cases_complete:
        issue("CHECK_NOT_RUN", "checks.split_coverage",
              "Complete split coverage was not checked because case records are unavailable or invalid.")
    gold_ids = set()
    for index, gold in records.get("gold", []):
        location = f"gold[{index}]"
        if not _keys(gold, "case_id expected review_status reviewed_by", ignore_attributes=v2):
            gold_complete = False
            issue("SCHEMA", location, "Gold fields must match schema v1 exactly.")
            continue
        if (not _id(gold["case_id"]) or not _text(gold["expected"], 10000)
                or not _text(gold["reviewed_by"])):
            gold_complete = False
            issue("SCHEMA", location, "Gold fields have invalid types or values.")
            continue
        if gold["review_status"] != "APPROVED":
            issue("GOLD_APPROVAL", location, "Gold must declare APPROVED review status.")
        case_id = gold["case_id"]
        if case_id in gold_ids:
            issue("DUPLICATE_GOLD", location, "Gold case IDs must be unique.")
        gold_ids.add(case_id)
        if case_id not in cases and cases_complete:
            issue("UNMATCHED_GOLD", location, "Gold requires a corresponding case.")
        elif case_id in cases and gold["reviewed_by"].strip().casefold() in creators_by_case[case_id]:
            issue("SELF_REVIEW", location, "Reviewer and creator declarations must differ.")
    if not cases_complete or not gold_complete:
        issue("CHECK_NOT_RUN", "checks.case_gold_coverage",
              "Complete case-to-gold coverage was not checked because prerequisite records are unavailable or invalid.")
    if cases_complete and gold_complete:
        for case_id, location in cases.items():
            if case_id not in gold_ids:
                issue("MISSING_GOLD", location if v2 else "gold",
                      "Every case requires a corresponding gold record.")
                if not v2:
                    break  # Preserve the single aggregate v1 diagnostic.
    return finish()
