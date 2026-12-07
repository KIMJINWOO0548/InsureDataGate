"""Validate v2 extension columns against a pinned dataset contract."""

import math
import re
from dataclasses import dataclass

from .report_v2 import POLICY_VERSION, EventCollector

SCHEMA_VERSION = "insuredatagate.contract.v1"
ROW_LIMIT = 10_000
COLUMN_LIMIT = 64
BASIS_POINTS = 10_000
NULL_SPIKE_BPS = 1_000
MIN_DRIFT_ROWS = 30

_COLUMN_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")
_DATASET_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_INTEGER = re.compile(r"-?(?:0|[1-9][0-9]*)")
_RESERVED = {
    "cases": frozenset(
        (
            "case_id",
            "group_id",
            "split",
            "source_ids",
            "input",
            "created_by",
            "attributes",
        )
    ),
    "gold": frozenset(
        ("case_id", "expected", "review_status", "reviewed_by", "attributes")
    ),
}
_COLUMN_TYPES = ("string", "number", "integer", "boolean")
_PII_KINDS = ("KR_RRN", "KR_ACCOUNT", "PAN", "KR_MOBILE", "EMAIL")
_PII_ALIASES = {
    "rrn": "KR_RRN",
    "resident_registration_number": "KR_RRN",
    "account_no": "KR_ACCOUNT",
    "account_num": "KR_ACCOUNT",
    "bank_account": "KR_ACCOUNT",
    "card_number": "PAN",
    "pan": "PAN",
    "mobile": "KR_MOBILE",
    "mobile_number": "KR_MOBILE",
    "email": "EMAIL",
    "email_address": "EMAIL",
}
_COLUMN_FIELDS = frozenset(("type", "nullable", "pii_kind"))
_BASELINE_COLUMN_FIELDS = _COLUMN_FIELDS | {"null_count", "max_null_bps"}


class ContractError(ValueError):
    """Carry a fixed diagnostic code without input values."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True, slots=True)
class JsonNumber:
    """Number token captured by the strict JSON parser."""

    lexeme: str
    integer: bool


@dataclass(frozen=True, slots=True)
class ColumnSpec:
    type: str
    nullable: bool
    pii_kind: str | None


@dataclass(frozen=True, slots=True)
class BaselineColumn:
    spec: ColumnSpec
    null_count: int
    max_null_bps: int


@dataclass(frozen=True, slots=True)
class BaselineTable:
    row_count: int
    columns: dict[str, BaselineColumn]


@dataclass(frozen=True, slots=True)
class Contract:
    dataset_id: str
    baseline_release_version: str
    tables: dict[str, BaselineTable]


Columns = dict[str, dict[str, ColumnSpec]]
TableRows = dict[str, list[tuple[int, dict]] | None]


def pii_kind_for_column(name: str, declared_kind: str | None = None) -> str | None:
    """Recover a known alias even when the candidate declaration was invalid."""
    return _PII_ALIASES.get(name) or (
        declared_kind if declared_kind in _PII_KINDS else None
    )


def _fields(value, expected):
    return type(value) is dict and value.keys() == expected


def _column_map(value, table, code):
    if (
        type(value) is not dict
        or len(value) > COLUMN_LIMIT
        or any(
            type(name) is not str
            or not _COLUMN_NAME.fullmatch(name)
            or name in _RESERVED[table]
            for name in value
        )
    ):
        raise ContractError(code)
    return value


def _parse_spec(name, value, fields, code):
    if not _fields(value, fields):
        raise ContractError(code)
    column_type, nullable, pii_kind = (
        value["type"],
        value["nullable"],
        value["pii_kind"],
    )
    if (
        column_type not in _COLUMN_TYPES
        or type(nullable) is not bool
        or (pii_kind is not None and pii_kind not in _PII_KINDS)
        or pii_kind_for_column(name, pii_kind) != pii_kind
        or (pii_kind is not None and column_type != "string")
    ):
        raise ContractError(code)
    return ColumnSpec(column_type, nullable, pii_kind)


def parse_columns(value: object) -> Columns:
    """Parse exactly the cases and gold extension declarations."""
    code = "CONTRACT_COLUMNS_INVALID"
    if not _fields(value, _RESERVED.keys()):
        raise ContractError(code)
    return {
        table: {
            name: _parse_spec(name, spec, _COLUMN_FIELDS, code)
            for name, spec in _column_map(value[table], table, code).items()
        }
        for table in _RESERVED
    }


def _bounded_int(value, low, high, code):
    if (
        isinstance(value, JsonNumber)
        and value.integer
        and len(value.lexeme) <= 128
        and _INTEGER.fullmatch(value.lexeme)
    ):
        value = int(value.lexeme)
    if type(value) is not int or not low <= value <= high:
        raise ContractError(code)
    return value


def _parse_table(value, table, code):
    if not _fields(value, {"row_count", "columns"}):
        raise ContractError(code)
    row_count = _bounded_int(value["row_count"], 1, ROW_LIMIT, code)
    columns = {}
    for name, column in _column_map(value["columns"], table, code).items():
        spec = _parse_spec(name, column, _BASELINE_COLUMN_FIELDS, code)
        null_count = _bounded_int(column["null_count"], 0, row_count, code)
        cap = _bounded_int(column["max_null_bps"], 0, BASIS_POINTS, code)
        if (
            not spec.nullable and (null_count != 0 or cap != 0)
        ) or null_count * BASIS_POINTS > cap * row_count:
            raise ContractError(code)
        columns[name] = BaselineColumn(spec, null_count, cap)
    return BaselineTable(row_count, columns)


def parse_contract(value: object) -> Contract:
    """Validate metadata and aggregate statistics from a checked baseline."""
    code = "CONTRACT_INVALID"
    if not _fields(
        value,
        {
            "schema_version",
            "policy_version",
            "dataset_id",
            "baseline_release_version",
            "tables",
        },
    ):
        raise ContractError(code)
    dataset_id = value["dataset_id"]
    version = value["baseline_release_version"]
    if (
        value["schema_version"] != SCHEMA_VERSION
        or value["policy_version"] != POLICY_VERSION
        or type(dataset_id) is not str
        or not _DATASET_ID.fullmatch(dataset_id)
        or type(version) is not str
        or not 1 <= len(version) <= 128
        or not version.strip()
        or not _fields(value["tables"], _RESERVED.keys())
    ):
        raise ContractError(code)
    tables = {
        table: _parse_table(value["tables"][table], table, code) for table in _RESERVED
    }
    if tables["cases"].row_count != tables["gold"].row_count:
        raise ContractError(code)
    return Contract(dataset_id, version, tables)


def _matches_type(value, spec):
    if spec.type == "string":
        return type(value) is str
    if spec.type == "boolean":
        return type(value) is bool
    if isinstance(value, JsonNumber):
        return spec.type == "number" or value.integer
    if type(value) is int:
        return True
    return spec.type == "number" and type(value) is float and math.isfinite(value)


def _compare_declarations(table, baseline, candidate, slots, events):
    baseline_slots = {
        name: index for index, name in enumerate(sorted(baseline), start=1)
    }
    for name in baseline.keys() - candidate.keys():
        events.add(
            "contract",
            "CONTRACT_COLUMN_REMOVED",
            f"baseline.{table}.columns[{baseline_slots[name]}]",
        )
    for name, spec in candidate.items():
        location = f"candidate.{table}.columns[{slots[name]}]"
        if name not in baseline:
            if spec.nullable:
                events.add(
                    "contract", "CONTRACT_COLUMN_ADDED", location, severity="INFO"
                )
            else:
                events.add("contract", "CONTRACT_REQUIRED_ADDED", location)
        elif spec != baseline[name].spec:
            events.add("contract", "CONTRACT_COLUMN_CHANGED", location)


def _count_nulls(table, candidate, rows, slots, events):
    if not rows:
        return None
    nulls = dict.fromkeys(candidate, 0)
    valid = True
    for line, row in rows:
        location = f"{table}[{line}]"
        attributes = row.get("attributes")
        if (
            type(attributes) is not dict
            or len(attributes) > COLUMN_LIMIT
            or any(type(key) is not str for key in attributes)
        ):
            events.add("contract", "CONTRACT_ROW_SHAPE", f"{location}.attributes")
            valid = False
            continue
        unknown = attributes.keys() - candidate.keys()
        if unknown:
            for index, name in enumerate(sorted(attributes), start=1):
                if name in unknown:
                    events.add(
                        "contract", "CONTRACT_ROW_SHAPE", f"{location}.keys[{index}]"
                    )
            valid = False
        for name, spec in candidate.items():
            cell = f"{location}.attributes[{slots[name]}]"
            if name not in attributes:
                events.add("contract", "CONTRACT_ROW_SHAPE", cell)
            elif attributes[name] is None:
                if spec.nullable:
                    nulls[name] += 1
                    continue
                events.add("contract", "CONTRACT_NULL_REQUIRED", cell)
            elif not _matches_type(attributes[name], spec):
                events.add("contract", "CONTRACT_VALUE_TYPE", cell)
            else:
                continue
            valid = False
    return nulls if valid else None


def _compare_null_rates(table, baseline, candidate, row_count, nulls, slots, events):
    for name, prior in baseline.columns.items():
        if name not in candidate or not (
            prior.spec.nullable and candidate[name].nullable
        ):
            continue
        location = f"candidate.{table}.columns[{slots[name]}]"
        count = nulls[name]
        metrics = {
            "baseline_rows": baseline.row_count,
            "baseline_nulls": prior.null_count,
            "candidate_rows": row_count,
            "candidate_nulls": count,
        }
        if count * BASIS_POINTS > prior.max_null_bps * row_count:
            events.add("contract", "CONTRACT_NULL_CAP", location, metrics=metrics)
        if min(baseline.row_count, row_count) < MIN_DRIFT_ROWS:
            events.add("contract", "CONTRACT_LOW_SAMPLE", location, severity="INFO")
        elif (
            BASIS_POINTS * (count * baseline.row_count - prior.null_count * row_count)
            >= NULL_SPIKE_BPS * row_count * baseline.row_count
        ):
            events.add("contract", "CONTRACT_NULL_SPIKE", location, metrics=metrics)


def check_contract(
    baseline: Contract | None,
    columns: Columns | None,
    rows: TableRows,
    *,
    events: EventCollector,
) -> bool:
    """Compare declarations and complete row profiles, returning coverage completeness."""
    complete = baseline is not None and columns is not None
    if not complete:
        events.incomplete("contract", "checks.contract")
    if columns is None:
        return False
    for table, candidate in columns.items():
        slots = {name: index for index, name in enumerate(sorted(candidate), start=1)}
        if baseline is not None:
            _compare_declarations(
                table, baseline.tables[table].columns, candidate, slots, events
            )
        table_rows = rows.get(table)
        nulls = _count_nulls(table, candidate, table_rows, slots, events)
        if nulls is None:
            events.incomplete("contract", f"checks.contract.{table}")
            complete = False
        elif baseline is not None:
            _compare_null_rates(
                table,
                baseline.tables[table],
                candidate,
                len(table_rows),
                nulls,
                slots,
                events,
            )
    return complete
