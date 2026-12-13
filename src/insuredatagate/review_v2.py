"""Project untrusted v2 results onto bounded, fixed-language review evidence."""

import re
from collections import Counter
from dataclasses import dataclass

from .data_contract import BASIS_POINTS, MIN_DRIFT_ROWS, NULL_SPIKE_BPS, ROW_LIMIT
from .report_v2 import (
    CODES,
    DETAIL_LIMIT,
    GATES,
    POLICY_VERSION,
    SCHEMA_VERSION,
    checked_pii_counts,
    public_event,
    severity_for,
)

GUIDANCE = {
    "PII_UNMASKED": (
        "마스킹되지 않은 개인정보",
        "해당 위치에서 원문을 제거하세요. 지정된 개인정보 열은 유형에 맞는 마스킹 토큰만 남기고 다시 검사하세요.",
    ),
    "PII_MASK_INVALID": (
        "잘못된 마스킹 형식",
        "열에 지정한 유형과 대소문자, 대괄호를 확인하세요. 예시 토큰 앞뒤에 다른 문자를 붙이지 마세요.",
    ),
    "PII_SUSPECTED": (
        "식별번호로 의심되는 패턴",
        "합성 식별자와 계좌번호를 로컬에서 구분하세요. 민감한 값은 삭제하거나 마스킹하세요.",
    ),
    "CHECK_NOT_RUN": (
        "완료하지 못한 검사",
        "파일 읽기와 레코드 형식, 계약 설정에 관한 오류를 먼저 고친 뒤 전체 검사를 다시 실행하세요.",
    ),
    "CONTRACT_NULL_SPIKE": (
        "NULL 비율 급증",
        "기준보다 NULL 비율이 10%p 이상 높습니다. 수집 누락과 열 매핑 변경을 확인하세요.",
    ),
    "CONTRACT_NULL_CAP": (
        "NULL 허용 상한 초과",
        "기준 계약의 열별 상한과 누락된 값의 원인을 확인하세요. 표본이 작아도 상한은 적용됩니다.",
    ),
    "CONTRACT_NULL_REQUIRED": (
        "필수 값 누락",
        "해당 행의 필수 열에 계약에서 정한 형식으로 값을 채우세요.",
    ),
    "CONTRACT_LOW_SAMPLE": (
        "비율 비교 표본 부족",
        "기준과 후보에 각각 30행 이상 있어야 급증을 판정합니다. NULL 상한 결과는 별도로 확인하세요.",
    ),
    "CONTRACT_COLUMN_ADDED": (
        "선택 열 추가",
        "새 열을 사용하는 도구가 추가 열과 NULL을 처리할 수 있는지 확인하세요.",
    ),
    "CONTRACT_REQUIRED_ADDED": (
        "필수 열 추가",
        "기존 소비자가 필수 열을 제공할 수 있는지 검토하고 호환되는 스키마로 전환하세요.",
    ),
    "CONTRACT_COLUMN_CHANGED": (
        "열 정의 변경",
        "기준의 자료형, NULL 허용 여부와 개인정보 유형을 후보 선언과 대조하세요.",
    ),
    "CONTRACT_COLUMN_REMOVED": (
        "기준 열 삭제",
        "삭제나 이름 변경을 확인하고 기준 계약에 필요한 열을 복원하세요.",
    ),
    "CONTRACT_COLUMNS_INVALID": (
        "열 선언 오류",
        "매니페스트의 두 테이블에 올바른 열 이름, 자료형, NULL 및 마스킹 정책을 선언하세요.",
    ),
    "CONTRACT_DATASET_MISMATCH": (
        "계약 대상 불일치",
        "같은 데이터셋에 대해 검토된 계약 파일과 해시를 선택하세요.",
    ),
    "CONTRACT_INVALID": (
        "기준 계약 형식 오류",
        "계약 버전과 표별 행 수, 열 정의, NULL 수와 상한을 확인하세요.",
    ),
    "CONTRACT_PIN_INVALID": (
        "계약 해시 형식 오류",
        "독립적으로 검토한 계약의 SHA-256을 소문자 16진수 64자로 입력하세요.",
    ),
    "CONTRACT_PIN_MISMATCH": (
        "계약 해시 불일치",
        "검토본의 해시와 계약 파일 버전을 대조하세요. 현재 파일의 해시로 자동 교체하지 마세요.",
    ),
    "CONTRACT_READ": (
        "계약 파일 읽기 실패",
        "검토한 계약 파일의 로컬 위치, 읽기 권한과 크기를 확인하세요.",
    ),
    "CONTRACT_REQUIRED": (
        "기준 계약 필요",
        "계약 파일과 독립적으로 확인한 SHA-256을 함께 지정하세요.",
    ),
    "CONTRACT_ROLE_CONFLICT": (
        "계약 파일 중복 사용",
        "계약 파일을 매니페스트와 각 데이터 파일에서 분리하세요.",
    ),
    "CONTRACT_ROW_SHAPE": (
        "행의 열 구성 불일치",
        "선언된 열과 해당 행의 attributes 키를 대조해 누락과 추가 키를 수정하세요.",
    ),
    "CONTRACT_VALUE_TYPE": (
        "열의 값 형식 불일치",
        "표시된 행의 자료형을 열 선언에 맞게 수정하세요. 문자열과 숫자를 구분하세요.",
    ),
    "DUPLICATE_CASE": (
        "사례 ID 중복",
        "서로 다른 사례에 고유한 ID를 지정하고 정답 연결을 다시 대조하세요.",
    ),
    "DUPLICATE_GOLD": (
        "정답 ID 중복",
        "사례마다 독립적으로 검토된 정답 하나만 연결하세요.",
    ),
    "DUPLICATE_ROLE": (
        "파일 역할 중복",
        "출처와 사례, 정답에 서로 다른 파일을 사용하세요.",
    ),
    "DUPLICATE_SOURCE": (
        "출처 ID 중복",
        "각 출처에 고유한 ID를 지정하고 사례의 참조를 확인하세요.",
    ),
    "EMPTY_SPLIT": (
        "빈 데이터 분할",
        "학습, 검증, 테스트에 각각 독립된 사례를 배정하세요.",
    ),
    "FILE_READ": (
        "파일 읽기 실패",
        "로컬 파일의 위치, 읽기 권한, 허용 크기와 연결 경로 여부를 확인하세요.",
    ),
    "GOLD_APPROVAL": (
        "정답 검토 확인 필요",
        "독립 검토를 마친 뒤 검토자와 검토 결과를 정확히 기록하세요.",
    ),
    "GROUP_LEAKAGE": (
        "그룹이 여러 분할에 포함됨",
        "연관된 사례 그룹을 하나의 분할에만 배정하세요.",
    ),
    "HASH_MISMATCH": (
        "파일 해시 불일치",
        "선언한 버전과 실제 파일을 대조하세요. 의도한 변경을 확인한 뒤에만 해시를 갱신하세요.",
    ),
    "INPUT_LEAKAGE": (
        "분할 간 동일 입력",
        "정규화한 입력이 같은 사례를 찾아 서로 다른 분할에 중복되지 않게 조정하세요.",
    ),
    "INVALID_JSON": (
        "매니페스트 구문 오류",
        "UTF-8 JSON 객체의 구문과 중복 키, 허용하는 값의 형식을 확인하세요.",
    ),
    "INVALID_JSONL": (
        "레코드 구문 오류",
        "해당 줄에 UTF-8 JSON 객체가 정확히 하나 있는지 확인하세요.",
    ),
    "INVALID_UTF8": (
        "텍스트 인코딩 오류",
        "파일을 BOM 없는 UTF-8로 저장하고 의도한 파일인지 검토하세요.",
    ),
    "MISSING_GOLD": (
        "연결된 정답 없음",
        "각 사례에 같은 ID의 검토된 정답을 연결하세요. 행 번호가 없으면 전체 검사를 다시 실행하세요.",
    ),
    "RECORD_COUNT": (
        "레코드 수 오류",
        "각 파일의 행 수가 허용 범위에 있는지 확인하세요.",
    ),
    "SCHEMA": (
        "입력 형식 오류",
        "필수 필드와 허용된 자료형, 합성 데이터 선언을 확인하세요.",
    ),
    "SELF_REVIEW": (
        "작성자와 검토자 동일",
        "다른 검토자가 직접 확인한 뒤 실제 검토자를 기록하세요.",
    ),
    "SOURCE_APPROVAL": (
        "출처 사용 선언 확인 필요",
        "출처의 사용 권리와 승인 내역을 확인하고 실제 검토 결과를 기록하세요.",
    ),
    "SOURCE_REFERENCE": (
        "출처 참조 오류",
        "사례가 매니페스트에 선언된 출처를 중복 없이 참조하는지 확인하세요.",
    ),
    "UNMATCHED_GOLD": (
        "사례 없는 정답",
        "정답 ID와 연결되는 사례가 있는지 확인하세요.",
    ),
    "UNSAFE_PATH": (
        "허용되지 않는 파일 경로",
        "데이터셋 폴더 안의 일반 파일을 사용하고 링크와 상위 폴더 참조를 제거하세요.",
    ),
    "V2_MANIFEST_REQUIRED": (
        "v2 매니페스트 필요",
        "기준 계약을 적용할 v2 매니페스트를 선택하세요.",
    ),
}

_LIMIT = 1_000_000_000
_NULL_CODES = {"CONTRACT_NULL_CAP", "CONTRACT_NULL_SPIKE"}
_FIELDS = {
    "schema_version",
    "policy_version",
    "status",
    "checks",
    "events",
    "counts",
    "omitted_events",
    "manifest_sha256",
    "contract_sha256",
}


@dataclass(frozen=True)
class Detail:
    gate: str
    code: str
    location: str
    mask: str
    metrics: tuple | None
    kind: str | None


def _metrics(code, value):
    if type(value) is not dict or len(value) != 4:
        return None
    result = []
    for side in ("baseline", "candidate"):
        rows, nulls = value.get(side + "_rows"), value.get(side + "_nulls")
        if not (
            type(rows) is int
            and type(nulls) is int
            and 0 <= nulls <= rows <= ROW_LIMIT
            and rows > 0
        ):
            return None
        result.append((nulls, rows))
    (before, base), (after, rows) = result
    increase = after * base - before * rows
    # A valid baseline already satisfies the cap. A breach must exceed it.
    if increase <= 0:
        return None
    if code == "CONTRACT_NULL_SPIKE" and (
        min(base, rows) < MIN_DRIFT_ROWS
        or BASIS_POINTS * increase < NULL_SPIKE_BPS * base * rows
    ):
        return None
    return tuple(result)


def _details(events):
    for event in events[:DETAIL_LIMIT]:
        fields = public_event(event)
        if fields:
            code, location, summary = fields
            yield Detail(
                event["gate"].lower(),
                code,
                location,
                summary if code.startswith("PII_") else "",
                _metrics(code, event.get("metrics")) if code in _NULL_CODES else None,
                event.get("kind") if code.startswith("PII_") else None,
            )


def _consistent(report, checks, counts, details):
    if (
        set(report) - {"pii_counts"} != _FIELDS
        or report["policy_version"] != POLICY_VERSION
        or report["schema_version"] != SCHEMA_VERSION
    ):
        return False
    if type(report["events"]) is not list or len(report["events"]) != len(details):
        return False
    if type(report["counts"]) is not dict or report["counts"] != counts:
        return False
    total, omitted = sum(counts.values()), report["omitted_events"]
    if (
        total > _LIMIT
        or type(omitted) is not int
        or omitted != total - len(details)
        or len(details) != min(DETAIL_LIMIT, total)
    ):
        return False
    shown = Counter(d.code for d in details)
    if any(n > counts.get(code, 0) for code, n in shown.items()):
        return False
    for event, item in zip(report["events"], details):
        expected = {"code", "gate", "location", "severity", "summary"}
        if item.mask:
            expected.add("kind")
        if item.code in _NULL_CODES:
            expected.add("metrics")
            if not item.metrics:
                return False
        if (
            set(event) != expected
            or type(event["summary"]) is not str
            or event["summary"] != (item.mask or item.code)
        ):
            return False

    if (
        "pii_counts" in report
        and checked_pii_counts(report["pii_counts"], counts, report["events"]) is None
    ):
        return False

    raw = report["checks"]
    if type(raw) is not dict or set(raw) != set(GATES) or len(checks) != len(GATES):
        return False
    missing = set()
    for gate, (status, complete) in checks.items():
        failed = any(
            code != "CHECK_NOT_RUN" and severity_for(code) == "FAIL"
            for code in CODES[gate] & counts.keys()
        )
        if status != ("FAIL" if failed else "PASS" if complete else "NOT_RUN"):
            return False
        if not complete:
            missing.add(gate)
    not_run = {d.gate for d in details if d.code == "CHECK_NOT_RUN"}
    unchecked = counts.get("CHECK_NOT_RUN", 0)
    if (
        bool(unchecked) != bool(missing)
        or not not_run <= missing
        or unchecked - shown["CHECK_NOT_RUN"] < len(missing - not_run)
    ):
        return False

    passed = all(status == "PASS" for status, _ in checks.values())
    if type(report["status"]) is not str or report["status"] != (
        "PASS" if passed else "BLOCK"
    ):
        return False
    hashes = (report["manifest_sha256"], report["contract_sha256"])
    return hashes == (None, None) or (
        passed
        and all(
            type(value) is str and re.fullmatch("[0-9a-f]{64}", value)
            for value in hashes
        )
    )


def project(report):
    """Salvage only safe evidence on an inconsistent report. Never infer a PASS."""
    checks = {}
    raw = report.get("checks")
    if type(raw) is dict:
        for gate in GATES:
            entry = raw.get(gate)
            if type(entry) is dict and set(entry) == {"status", "coverage_complete"}:
                status, complete = entry["status"], entry["coverage_complete"]
                if type(status) is str and type(complete) is bool:
                    checks[gate] = (status, complete)
    raw = report.get("counts")
    counts = {}
    if type(raw) is dict:
        counts = {
            code: raw[code]
            for code in GUIDANCE
            if type(raw.get(code)) is int and 0 < raw[code] <= _LIMIT
        }
    events = report.get("events")
    details = list(_details(events)) if type(events) is list else []
    valid = _consistent(report, checks, counts, details)
    if not valid:
        checks = dict.fromkeys(GATES, ("NOT_RUN", False))
        counts = dict(Counter(item.code for item in details))
    return valid, checks, counts, details
