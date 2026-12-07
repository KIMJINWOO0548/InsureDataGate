# InsureDataGate v2 구현 설계서

> 구현 작업은 Superpowers의 `subagent-driven-development` 또는 `executing-plans`로 단계별 진행한다. 체크박스는 구현 시점에 사용한다.

**목표** — 합성 보험 데이터셋의 PII 마스킹과 데이터 계약을 오프라인에서 확인하고, 검증된 스냅샷만 내보낸다.

**아키텍처** — Python 공통 검증기가 기존 무결성, PII, 데이터 계약을 판정한다. 내부 읽기 문맥과 공개 보고서를 분리한다. Windows 앱은 같은 CLI를 호출하고 `Verify`의 기존 매트릭스에서 합성 회귀를 실행한다.

**기술** — Python 3.11+ 표준 라이브러리와 `unittest`, Windows x64 WPF/.NET 10과 번들 Python 3.12, GitHub Actions `Verify`.

**상태** — 구현 제안. 기준 코드는 `main`의 `d13944e`다. 보고서 좌표, 입력 한도, CLI의 실패 처리처럼 기존 제안에 열려 있던 부분을 여기서 구체화한다. [v2 설계 제안](../../INSUREDATAGATE_V2_DESIGN.md) · [현행 계약](../../CONTRACT.md)

## 공통 제약과 판정 경계

- 합성 전용이다. 런타임은 파일을 로컬에서 읽으며 패키지 설치, 네트워크 호출, 원본 변경, 자동 마스킹·기준 갱신을 수행하는 단계가 없다. `PASS`는 실행한 로컬 규칙의 통과다.
- v1의 `verify(Path)` 호출, 보고서 정확한 키, `read_snapshot()`의 문맥 대조, 기존 비교·인덱스 의미를 보존한다. 아래에서 사용하는 v2 매니페스트와 기준의 버전 표기는 배포 패키지 버전과 독립적이다.
- 유효하게 파싱된 v2 시도는 새 보고서로 판정한다. 두 계약 옵션 중 하나라도 지정하면 명시적 v2다. 후보가 v1이거나 매니페스트를 읽거나 파싱할 수 없어도 이 모드를 유지한다. 옵션 없이 `manifest.v2`가 확인되면 `CONTRACT_REQUIRED`로 차단한다. 계약 옵션 중 하나만 전달되었거나 기대 해시의 모양이 틀리면 `BLOCK/1`이다. 옵션 값 자체를 누락한 구문 오류, 알 수 없는 인수, 파일 출력 오류는 `2`다. 구문 오류에는 인수 원문 없이 고정 문구를 사용한다.
- 검토자가 선택한 기준 파일 경로와 그 바이트 SHA-256을 입력으로 받는다. 실제 릴리스 자동화는 보호된 리비전의 검사기·호출 정의·기준·기대 해시를 사용하고 후보에서는 데이터 파일을 읽는다. `Verify`의 PR 실행은 후보 코드의 회귀 검사다.
- `safe_read()`의 파일·크기·symlink/reparse 거부를 재사용한다. Windows에서 명시적 v2 실행은 호출자 경로의 UNC·장치 네임스페이스를 첫 I/O 전에 거부한다. Windows 앱의 v2 검사에서는 로컬 고정 드라이브를 사용한다. 계약 인자 없이 발견한 v2는 매니페스트 판독 후 참조 파일을 읽기 전에 차단한다. OS가 로컬 경로 뒤에 연결한 원격 파일시스템과 적대적 파일 교체·하드링크는 기존 오프라인 사용 전제의 범위 밖이다. 기준은 후보 매니페스트 또는 참조 파일과 같은 경로 역할을 가질 수 없다.

## 구현 파일과 인터페이스

표의 새 경로와 테스트는 이후 구현 단계에서 만든다. 이 문서는 경계에 필요한 이름만 고정한다.

| 파일 | 책임과 연결점 |
| --- | --- |
| [`validator.py`](../../../src/insuredatagate/validator.py) | 기존 검증을 읽기 결과에 적용하는 내부 루틴으로 추출한다. `_inspect_v2()`가 안전한 보고서와 비공개 관찰 문맥을 함께 만든다. 공개 `verify()`는 보고서만 반환한다. `read_snapshot()`의 v1 계약은 그대로 사용한다. |
| `src/insuredatagate/data_contract.py` | 테이블별 선언, 타입, 행 검증, 정수 비교와 NULL 집계의 소유자다. 파싱한 객체를 받아 검사 결과를 공통 이벤트 생성기에 전달한다. |
| `src/insuredatagate/pii.py` | 한 값에서만 탐지한다. 필드의 NULL 및 타입 판정은 호출자가 처리한다. 반환하는 발견 항목에는 규칙 코드·유형·심각도만 둔다. 원문 좌표는 검사 도중의 비교에 사용하고 출력하지 않는다. |
| `src/insuredatagate/report_v2.py`, [`reporting.py`](../../../src/insuredatagate/reporting.py) | `report_v2.py`는 이벤트 등록 규칙, 안전 좌표, 상태·집계·상세 목록 산출을 소유한다. `reporting.render_html()`은 v2 버전 분기에서 이 투영의 필드만 HTML로 렌더링한다. |
| [`cli.py`](../../../src/insuredatagate/cli.py), `comparison.py`, `fact_review.py`, `duplicate_review.py`, `rights_review.py` | CLI는 옵션과 종료 코드·출력만 처리한다. 각 레거시 소비자는 v2 매니페스트를 `V2_COMMAND_UNSUPPORTED`로 차단한 뒤 자기 보고서 형식에 접근한다. |
| [`ReviewWindow.xaml.cs`](../../../desktop/InsureDataGate.Desktop/ReviewWindow.xaml.cs), `ReviewWindow.xaml`, `InspectionReportV2.cs` | 화면·프로세스 상태는 창에 둔다. `InspectionReportV2.Parse(string json, bool live)`와 `ToArchiveJson()`은 파일 및 UI 제어에 의존하지 않는 파서와 직렬화다. |

Python 모듈 경계는 다음 시그니처를 사용한다. `Columns`는 테이블명 → 컬럼명 → `ColumnSpec` 맵이다. `TableRows`는 테이블명 → `(원본 행 번호, 파싱한 객체)` 목록의 맵이며, 완전한 읽기가 불가능한 테이블의 목록은 `None`이다. `check_contract()`는 필수 비교와 행 검사의 완결 여부를 반환한다. 행 구조가 유효하되 행 수가 작아 정책에 따라 상대 비교만 생략된 경우는 완결이다. `Contract`는 아래의 기준 데이터 구조다. `V2Snapshot`은 관찰한 역할·경로·바이트 길이·SHA-256의 비공개 값이며 `PASS`에만 생성한다.

```python
# validator.py
def verify(manifest_path: Path, *, contract_path: Path | None = None,
           expected_contract_sha256: str | None = None) -> dict: ...
def _inspect_v2(manifest_path: Path, manifest_raw: bytes | None,
                contract_path: Path | None,
                expected_contract_sha256: str | None) -> tuple[dict, V2Snapshot | None]: ...
def _read_v2_snapshot(context: V2Snapshot) -> list[dict]: ...

# data_contract.py
def parse_contract(value: object) -> Contract: ...
def parse_columns(value: object) -> Columns: ...
def check_contract(baseline: Contract | None, columns: Columns | None, rows: TableRows,
                   *, events: EventCollector) -> bool: ...

# pii.py
def scan_scalar(value: str, *, kind: PiiKind | None = None) -> tuple[PiiFinding, ...]: ...
```

### 공통 검사와 재읽기

1. 매니페스트를 `safe_read()`로 한 번 읽고 기존 strict JSON 규칙으로 해석한다. 같은 바이트로 모드 판정과 매니페스트 해시를 만든다. 정식 v2 버전 문자열을 읽으면 v1 보고서에 ID·버전을 넣기 전에 분기한다. 명시적 v2에서 파싱 실패할 때도 `report.v2`를 반환한다.
2. v1과 v2의 매니페스트·행 키 허용 목록을 명시한다. v2의 기존 사례·정답 검증에는 원래 코어 필드만 전달하고, `attributes`는 계약 게이트가 처리한다. 기존 권리 선언, case↔gold 대응, 검토자 분리, split 누수 검사와 검증 위치를 재사용한다. 잘못된 레코드는 원래 1부터 시작한 JSONL 행 번호를 유지한다.
3. 참조를 안전하게 읽고 해시를 확인한다. 소스 본문은 UTF-8을 `LF`로 나누어 줄 번호를 매기고 `CRLF`에서 줄 끝의 `CR`을 제거한다. JSON/JSONL에서 파싱한 모든 키·스칼라의 검사 좌표를 구성한다. 유효하게 해석한 다른 파일의 독립 문제는 계속 수집한다. 저장소 계약의 크기 한도를 재사용하고 v2 JSON의 최대 깊이는 32, 숫자 토큰은 128자로 제한한다. 한도 위반, 해시 불일치, 파싱·읽기 실패 시 해당 범위는 미완료로 처리한다.
4. 숫자 토큰은 v2에서 `parse_int`·`parse_float` 훅으로 종류와 소스 표기를 보존한다. 중복 키, BOM, surrogate 및 비유한 상수 거부는 기존 검사와 공유한다. `integer`는 정수 토큰이고 `number`는 정수 또는 유한한 소수/지수 토큰이다. 부동소수점 변환을 피하고 소수/지수 유효성은 `Decimal`로 확인한다. 지수 절댓값은 10,000까지 허용한다. bool과 문자열은 숫자형 검사에서 배제한다. 분석은 숫자 토큰 전체를 사용하고 소수·지수 토큰을 정수 식별번호로 쪼개지 않는다. [Python 3.11 JSON 디코더](https://docs.python.org/3.11/library/json.html#json.loads)
5. export는 같은 검사를 처음부터 실행한다. `PASS`일 때만 `_read_v2_snapshot(context)`가 내부 문맥에 기록한 매니페스트·기준·모든 source·cases·gold의 관찰 SHA-256과 길이를 안전한 재읽기로 확인한다. `--expected-manifest-sha256`이 전달됐으면 관찰한 매니페스트와 일치해야 한다. 재읽어 확인한 cases 바이트를 파싱한 후 원래 순서로 `case_id`, `input`, `source_ids`만 직렬화한다. 불일치는 `SNAPSHOT_CHANGED/1`이며 `_write_new()`에 도달하지 않는다. v1 CLI의 기존 `verify(path)` → `read_snapshot(path, report)` 호출도 유지한다.
6. `compare`와 `review`는 양쪽 `verify()` 결과의 보고서 버전을 일반 투영보다 먼저 확인한다. `review-*`와 인덱스 경로도 v2 거절을 우선한다. 미지원 v2 입력은 고정 문구 `V2_COMMAND_UNSUPPORTED`로 처리한다. CLI는 stderr와 종료 코드 `1`만 반환하며 `--json`, `--report`, `--html`이 있어도 레거시 결과를 노출하거나 생성하지 않는다. 권리 검토 레코드와 저장 인덱스도 읽기 전에 차단한다. 직접 사용하는 레거시 Python API는 고정 메시지의 `ValueError` 하위 예외 `UnsupportedV2Error`를 사용한다.

## 데이터 형식과 판정 알고리즘

### 후보와 기준의 정확한 키

v2 매니페스트는 현행의 `schema_version`, `dataset_id`, `version`, `synthetic`, `sources`, `cases`, `gold`에 `columns`를 더한다. `schema_version`은 `insuredatagate.manifest.v2`다. 다음은 `columns` 값의 유효한 예다.

```json
{
  "cases": {"risk_band": {"type": "string", "nullable": true, "pii_kind": null}},
  "gold": {}
}
```

사례 행의 코어는 `case_id`, `group_id`, `split`, `source_ids`, `input`, `created_by`이고 정답 행의 코어는 `case_id`, `expected`, `review_status`, `reviewed_by`다. v2는 각 행에 `attributes` 객체를 추가한다. 위 선언이면 `cases`의 `attributes`는 예를 들어 `{"risk_band":null}`이며 `gold`는 `{}`다. 행마다 선언한 키가 모두 있어야 한다. v2 선언 이외의 최상위 키는 형식 오류다.

기준 파일은 후보와 별도로 전달한다. `insuredatagate.policy.v1`은 검사기가 지원하는 고정 정책 버전이다. 기준 파일의 원본 바이트는 전달된 `--contract-sha256`와 일치해야 한다.

```json
{
  "schema_version": "insuredatagate.contract.v1",
  "policy_version": "insuredatagate.policy.v1",
  "dataset_id": "fictional-risk-demo",
  "baseline_release_version": "0.1.0",
  "tables": {
    "cases": {
      "row_count": 30,
      "columns": {
        "risk_band": {"type": "string", "nullable": true, "pii_kind": null, "null_count": 3, "max_null_bps": 2500}
      }
    },
    "gold": {"row_count": 30, "columns": {}}
  }
}
```

- 정확한 키를 검사한다. 기준 파일은 1 MiB, 확장 컬럼은 테이블당 64개까지다. 이름은 `[a-z][a-z0-9_]{0,63}`이고 해당 테이블 코어 키와 `attributes`는 예약한다. `nullable`은 JSON bool만 받는다. 기준의 `row_count`는 1–10,000이고 cases와 gold의 전체 행 수가 같아야 한다. `null_count`는 0–`row_count`, `max_null_bps`는 0–10,000의 정수다. NULL 금지 컬럼은 두 NULL 필드가 모두 0이다. 검토할 기준을 산출하는 과정은 유지보수자가 완전한 합성 릴리스에서 수행한다.
- `pii_kind`는 `null` 또는 PII 5종 열거값이다. 알려진 ASCII 민감 별칭은 같은 유형의 `pii_kind`를 명시한다. 민감 컬럼의 타입은 `string`이다. 후보 선언이 잘못되어도 정확한 별칭 또는 기준이 분류한 위치에서 PII 마스크 검사를 계속한다.
- 구조 비교는 이름 맵의 차집합과 공통 부분으로 수행한다. 누락은 `CONTRACT_COLUMN_REMOVED`, 공통 컬럼에서 선언 타입·NULL 허용·PII 유형이 다르면 `CONTRACT_COLUMN_CHANGED`다. 새 nullable 키는 `CONTRACT_COLUMN_ADDED/INFO`, 새 비nullable 키는 `CONTRACT_REQUIRED_ADDED/FAIL`이다. 두 선언이 유효하면 행이 불완전해도 선언 차이는 계산한다. 행에서 키가 빠지거나 값이 잘못되면 `CONTRACT_ROW_SHAPE`, `CONTRACT_VALUE_TYPE`, `CONTRACT_NULL_REQUIRED` 중 해당 코드를 쓰고 해당 테이블의 비율 비교는 미완료 처리한다.

### NULL 비교와 경계

의미 있는 NULL은 JSON `null`뿐이다. `bn, b0`를 기준 행 수·NULL 수, `cn, c0`를 후보에서 관찰한 행 수·NULL 수, `cap`을 기준의 허용 상한(bp)으로 둔다. 분모를 검증한 뒤 정수 곱으로 비교한다.

```text
기준 자체 오류      10000 * b0 > cap * bn
후보 절대 상한 초과  10000 * c0 > cap * cn
후보 비율 급증      min(bn, cn) >= 30 and 10000 * (c0 * bn - b0 * cn) >= 1000 * cn * bn
```

NULL 급증과 절대 상한을 각각 보고한다. 두 비율을 비교할 최소 행 수 미달은 `CONTRACT_LOW_SAMPLE/INFO`로 남긴다. 절대 상한은 작은 후보에도 적용한다. 신규 호환 컬럼은 기준 통계가 없어 처음에는 행 품질만 확인한다. 필수 행 정보의 누락·빈 파일·파싱 실패는 비율 미완료이며 임의로 `0%`를 만들지 않는다. 회귀에서는 100/1,000에서 후보 199/1,000, 200/1,000, 201/1,000을 사용해 경계 직전·정확히·직후를 분리한다. 3/30과 8/40으로 서로 다른 분모를 검증한다. 절대 상한 1,000bp인 10행에서는 NULL 1개가 허용되고 2개에서 실패한다.

## PII 규칙의 구현 경계

탐지는 JSON이 해석한 문자열과 키, 정수 토큰, source의 개별 줄에 적용한다. 선언 SHA와 고정 열거값은 정확히 그 스키마 필드에 올바른 형식으로 들어온 경우에만 제외한다. 비교용으로 전각 ASCII `U+FF01–U+FF5E`, 공백 `U+00A0/U+202F/U+3000`, 대시 `U+2010/U+2011/U+2212`를 1대1로 ASCII에 대응시킨다. 원래 문자열과 줄 경계를 보존한다. 자유 텍스트 스캐너는 `splitlines()`의 결과에서 각 줄을 독립적으로 처리한다. 숫자 후보는 열린 문자열에서 발견하되 앞뒤에 추가 Unicode 십진 숫자가 있으면 부분 일치를 거부한다. 긴 숫자열의 앞부분에 맞춰 다시 탐지하지 않는다.

| 유형 | 후보 인식 | 경계 사례 |
| --- | --- | --- |
| `KR_RRN` | 6자리와 7자리 사이에 하이픈 하나 또는 구분 없음. 뒤 첫 자리 `1,2 → 1900`, `3,4 → 2000`으로 생년월일을 `date`로 검증한다. | 달력·윤년을 확인한다. 현재 시각, 지역코드, 구식 체크섬에 의존하지 않는다. |
| `KR_ACCOUNT` | `계좌번호`, `account_no`, `account_num`, `bank_account` 뒤 `:` 또는 `=` 다음의 8–20자리 숫자 후보를 확인한다. 해당 문맥 밖에서는 하이픈으로 나눈 2–5개 그룹이 각각 2–6자리이고 전체 8–20자리일 때 의심으로만 기록한다. | 문맥 없는 실제 달력 날짜 `YYYY-MM-DD`는 계좌 의심에서 제외한다. 민감 컬럼은 숫자 길이와 무관하게 아래 마스크 규칙을 적용한다. |
| `PAN` | 13–19자리 연속 숫자 또는 동일한 공백/대시로 나뉜 `4자리 그룹들 + 끝 1–4자리`, `4-6-4`, `4-6-5` 형식이다. Luhn 통과를 차단 조건으로 삼는다. `카드번호`, `card_number`, `pan`의 명시적 `:` 또는 `=` 문맥이면 지원 길이의 Luhn 실패도 차단한다. | 앞뒤에 붙은 숫자 때문에 후보 일부만 일치하는 경우와 서로 다른 줄·셀의 조각을 합치는 경우를 거부한다. |
| `KR_MOBILE` | `010` 또는 `+82` 다음 `10`에 4자리·4자리가 이어진다. 그룹 경계에 공백 또는 하이픈 하나를 허용한다. | `+82` 뒤 0을 붙이는 표기, 유선·과거 접두어·다른 국가는 이번 문법 범위 밖이다. |
| `EMAIL` | 점으로 구분된 ASCII 로컬파트와 `@` 뒤 2개 이상 점으로 나눈 ASCII 도메인 레이블. 로컬파트의 시작·끝·연속 점과 도메인 레이블의 시작·끝 하이픈을 막고 플러스 및 Punycode를 지원한다. | 문장 종결점 하나는 경계로 취급한다. 지원하지 않는 더 긴 유니코드 토큰에서 ASCII 일부만 탐지하지 않는다. |

분류한 컬럼의 비NULL 원래 값 전체는 정확한 `[REDACTED:<TYPE>]`이어야 한다. trim, 대소문자 변환, 일부 자릿수 보존은 마스크 통과 조건에서 제외한다. 올바른 마스크가 있는 자유 텍스트에서도 나머지 값을 검사한다. 비마스크 셀은 `PII_MASK_INVALID/FAIL`, 검증된 원문 후보는 `PII_UNMASKED/FAIL`, 문맥 없는 계좌 의심은 `PII_SUSPECTED/WARN`이다. 같은 값의 겹치는 패턴 일치는 `FAIL` 우선, 명시적 문맥 우선, 검증된 형식 우선, 고정 유형 순으로 대표를 고른다. 별개의 이유인 마스크 위반과 원문 탐지는 각각 집계한다. 위치가 같아도 서로 다른 원문 발생은 각각 센다. 위치 상세에 내부 매치 범위나 문자열을 포함하지 않는다.

## 공개 보고서와 Windows 상태

### 보고서 버전과 데이터 경계

정확한 루트 키는 `schema_version`, `status`, `checks`, `events`, `counts`, `omitted_events`, `manifest_sha256`, `contract_sha256`, `policy_version`이다. 다음은 게이트 결과와 이벤트 예다.

```json
{
  "checks": {
    "integrity": {"status": "PASS", "coverage_complete": true},
    "pii": {"status": "FAIL", "coverage_complete": true},
    "contract": {"status": "PASS", "coverage_complete": true}
  },
  "events": [{
    "gate": "PII", "code": "PII_UNMASKED", "severity": "FAIL",
    "kind": "EMAIL", "location": "cases[7].attributes[2]", "summary": "[REDACTED:EMAIL]"
  }],
  "counts": {"PII_UNMASKED": 1},
  "omitted_events": 0
}
```

- `checks`의 키는 `integrity`, `pii`, `contract`다. 검사한 범위에서 위반이 발견되면 `FAIL`이고 완결 여부는 별도 boolean으로 표시한다. 위반 확인 없이 필수 범위가 미완료이면 `NOT_RUN`이다. `CHECK_NOT_RUN`은 해당 게이트의 차단 사유이며 그 코드만으로 발견된 위반(`FAIL`)으로 바꾸지 않는다. 모두 `PASS`일 때만 최상위 `PASS`다. `BLOCK` 보고서의 두 해시는 `null`이다.
- 이벤트의 필수 키는 `gate`, `code`, `severity`, `location`, `summary`다. `kind`는 PII 이벤트의 필수 추가 키다. 비율 초과·급증의 추가 키 `metrics`는 `baseline_rows`, `baseline_nulls`, `candidate_rows`, `candidate_nulls`의 정수만 포함한다. 알려진 코드마다 게이트, 심각도, 위치 종류, 고정 문구를 등록한다. 기존 무결성 코드에 대해서도 이 매핑을 사용한다. 원시 v1 보고서나 렌더링한 메시지를 복사하지 않는다.
- 좌표는 생성된 슬롯·정수만 사용한다. 허용 형태는 `manifest`·`contract`·고정 필드 슬롯(예를 들어 `manifest.sources[1].path`), `sources[1].lines[1]`, `cases[1].input`, `gold[1].expected`, `{cases|gold}[1].attributes[1]`, `{baseline|candidate}.{cases|gold}.columns[1]`, `{manifest|contract|cases[1]|gold[1]}.keys[1]`, `checks`의 고정 검사 슬롯이다. `[...]` 안은 생성된 1기반 정수이며 sources는 최대 100, 행은 10,000, 선언 컬럼은 64, 줄·기타 키 순번은 1,048,576 이하로 제한한다. 선언 컬럼은 이름 정렬의 순서를 사용하고 미선언 키는 정렬 순번의 `keys` 위치로 표시한다. 중첩 입력의 세부 이름은 가장 가까운 생성 좌표로 치환한다.
- 한 항목을 수집할 때마다 전체 건수·완결·판정을 갱신한다. 상세는 `(gate, code, 좌표의 숫자별 순서, kind)` 정렬의 앞 200건만 유지한다. 빠진 건수는 `sum(counts.values()) - len(events)`다. 상세 제한은 입력 스캔과 판정에 영향을 주지 않는다. 저장 v2 보고서 파서는 상세 200건, UTF-8 1 MiB, 정수 집계 합 10억 이하와 불변식 일치 여부를 검사한다. JSON·HTML·사람용 출력은 같은 고정 문구와 안전 좌표를 사용한다.

### Windows 입출력 상태

- 계약 파일·기대 해시와 매니페스트 선택을 불변의 실행 입력으로 묶는다. `RunChecker`·`StartChecker`의 기존 UTF-8 번들 Python 호출에서 `--contract`, `--contract-sha256`를 `--` 앞에 전달한다. 검사 상태의 세대 번호를 두어 취소 또는 선택 변경 전의 완료 콜백이 새 화면 상태에 적용되지 않게 한다. argv와 예외 원문은 UI 상태나 로그로 흘리지 않는다.
- v2 라이브 `PASS`는 종료 코드 `0`, 정확한 v2 보고서, 세 게이트 `PASS`, 현재 실행의 계약 SHA 일치가 필요하다. `BLOCK/1`과 저장 보고서는 내보내기 불가다. 라이브 export 시 관찰 매니페스트 해시를 `--expected-manifest-sha256`으로, 계약 경로와 기대 해시를 원래 인자로 전달한다. 내보내기 실패, 재검사, 계약 변경 등에서는 취득한 권한을 폐기한다.
- 보고서 열람은 `JsonDocument`의 객체 속성을 열거해 정확한 키와 중복 여부를 검사하는 파서로 수행한다. 저장 파일에서 온 해시는 라이브 상태에 채택하지 않는다. WPF에서 저장할 때 검증한 필드만 정규화해 직렬화하고 두 해시는 `null`로 만든다. 저장본의 `PASS`는 해시가 없어도 열람 가능하다. 저장본과 라이브 v2의 제목, 저장·내보내기 알림, 오류는 고정 문구로 표시한다. v1 파서는 기존 동작을 유지한다. [Microsoft .NET `JsonElement.EnumerateObject`](https://learn.microsoft.com/en-us/dotnet/api/system.text.json.jsonelement.enumerateobject?view=net-10.0)

## 단계별 구현과 검증

PowerShell에서는 저장소 루트에서 `$env:PYTHONPATH = "$PWD\src"`와 `$env:PYTHONUTF8 = '1'`로 실행한다. 각 단계에서 해당 테스트를 먼저 작성하고 동작 위반으로 실패하는 것을 확인한다. 최소 구현 뒤 같은 명령, 필요한 기존 테스트, 마지막 전체 `unittest`를 실행하고 단계별 변경을 한 커밋으로 남긴다. 테스트 원문은 임시 디렉터리에서 생성한다. 픽스처를 바꿨으면 파일 해시를 다시 계산하여 기존 해시 오류로 새 테스트가 우연히 통과하는 일을 막는다. 누출 단언은 값이 아닌 고정 메시지만 출력한다.

### 1. 공통 검사와 v2 진입 경계

- [ ] `tests/test_v2_dispatch.py`의 `test_explicit_v2_never_falls_back`, `test_missing_pin_is_a_v2_block`, `test_existing_v1_report_contract`를 작성한다. 손상된 매니페스트와 v1 표기의 후보, pin 한쪽 누락과 잘못된 SHA 각각에서 `report.v2`와 `BLOCK`을 단언한다. 기존 유효 v1의 보고서 키·상태·비교가 동일한지 확인한다.
- [ ] `python -m unittest tests.test_v2_dispatch -v`로 새 분기 테스트의 실패를 확인한다. `validator.py`에서 읽은 매니페스트를 공유하는 모드 분기와 코어 검사 재사용을 구현한다. `report_v2.py`에 최소 판정·이벤트 타입을 만들고 아직 구현되지 않은 필수 검사는 해당 단계에서 `NOT_RUN`/`BLOCK`으로 둔다.
- [ ] 같은 명령을 통과시키고 `python -m unittest tests.test_validator tests.test_incomplete_validation tests.test_snapshot_context tests.test_comparison -v`를 실행한다. `refactor: share v1 and v2 input inspection`으로 커밋한다.

### 2. 기준 파일과 데이터 계약

- [ ] `tests/test_data_contract.py`에 `test_declared_changes_and_nullable_addition`, `test_null_rate_boundaries_and_small_tables`, `test_invalid_values_and_incomplete_profile`를 작성한다. 삭제·타입 변경·호환 추가 조합을 확인한다. 위의 경계 숫자, `29/30`행 경계, 0행·일부 행 손상, 순서 변경, 잘못된 기준 키·카운트·해시, `null`·누락·빈 문자열·0·`false`, `1`·`1.0`·`1e0`를 구분한다.
- [ ] `python -m unittest tests.test_data_contract -v`에서 실패를 확인한다. `data_contract.py`와 v2 관찰 문맥을 연결한다. 기준은 고정 해시와 데이터셋 ID를 확인하고 후보의 `columns` 설명과 독립적으로 파싱한다. 표의 차이 코드, 정수 비교식과 완결 조건을 구현한다.
- [ ] 같은 테스트와 `tests.test_v2_dispatch`를 통과시키고 `feat: validate pinned v2 data contracts`로 커밋한다.

### 3. PII와 누출 회귀

- [ ] `tests/test_pii.py`에 `test_five_kind_positives_and_negatives`, `test_exact_mask_and_raw_occurrence_are_independent`, `test_normalization_and_token_boundaries`를 작성한다. `.invalid` 이메일과 공개 테스트 PAN, 실제 발급과 충돌하지 않는 시험 형식을 사용한다. 일반 번호를 무작위 생성해 미할당으로 가정하지 않는다. 계좌 자유 텍스트 문법은 격리된 문법 테스트로, 명시적 계좌 컬럼은 비실재 비마스크 값으로 검증한다. 종류별 합성 FN·FP 허용치는 0이다.
- [ ] `python -m unittest tests.test_pii -v`에서 실패를 확인한다. `pii.py`의 규칙과 마스크 검증을 연결한다. 금액·날짜·유선·긴 숫자·여러 구분자, 전각·JSON 이스케이프와 텍스트 줄 경계, 민감 키·파일명·정수 토큰·source 내용, 같은 필드의 마스크와 원문을 각각 확인한다.
- [ ] 같은 테스트와 `tests.test_data_contract`를 통과시키고 `feat: enforce offline v2 PII masking`으로 커밋한다.

### 4. 공개 보고서·CLI·내보내기

- [ ] `tests/test_v2_cli.py`에 `test_check_redacts_all_sinks_even_for_malformed_inputs`, `test_late_failure_blocks_after_two_hundred_details`, `test_export_requires_the_same_pinned_snapshot`, `test_legacy_artifact_commands_refuse_v2`를 추가한다. 합성 마커는 원본과 정규화 형태로 stdout/stderr, 디코딩한 JSON, HTML 텍스트에서 부재를 확인한다. 불량 인수, 성공·실패 보고서, 차단 후 미생성, 기존 파일의 바이트 보존, 매니페스트·기준·source·cases·gold를 한 번에 하나씩 바꾼 쓰기 전 실패를 포함한다.
- [ ] `python -m unittest tests.test_v2_cli -v`로 실패를 확인한다. `report_v2.py`와 `render_html()` 버전 분기, CLI 옵션, 레거시 차단, 내부 문맥을 받는 v2 내보내기를 연결한다. 정상 export의 키는 기존 세 개이며 `input` 외 gold/확장 원문이 출력에 포함될 경로가 없어야 한다. 안전한 데이터 검사 단계에 네트워크 호출을 금지한 테스트도 추가한다.
- [ ] 같은 명령과 `python -m unittest tests.test_cli tests.test_release_safety tests.test_reporting tests.test_snapshot_context -v`를 통과시키고 `feat: add v2 reports and checked export`로 커밋한다.

### 5. Windows 앱과 Verify

- [ ] `tests/windows/ReportParserSmoke`에 `InspectionReportV2.cs`를 링크하는 NuGet 의존성 없는 .NET 10 콘솔 테스트 프로젝트를 만들고 `dotnet run --project tests/windows/ReportParserSmoke`에서 앱 파서가 아직 실패하는 사실을 확인한다. 합성 입력은 중복·추가 필드, 잘못된 좌표·길이, 불일치한 건수, 저장 PASS·위조 해시, `open → save`의 원문 재직렬화 방지를 포함한다.
- [ ] WPF에 `계약 파일`과 `기대 SHA-256` 입력을 추가하고, 승인 가능한 현재 실행의 결과에만 export 기능을 활성화한다. 단위 파서 테스트는 순수 상태를 확인하고, 매니페스트·계약 변경, 이전 비동기 응답, Esc 취소, 저장 보고서 열람은 배포 ZIP으로 확인한다.
- [ ] `.github/workflows/ci.yml`의 `Verify`에서 현재 `python -m unittest discover -s tests -v`로 새 Python 테스트가 검색되는지 확인한다. 기존 Windows 매트릭스 항목에만 .NET 10 SDK를 준비하고 콘솔 파서 검증을 추가한다. Ubuntu·Windows Python 테스트 이름, 기존 데모, 패키지·브라우저 작업을 유지한다. 원문 픽스처, 보고서, 내보내기 파일을 새 CI 아티팩트로 올리지 않는다.
- [ ] 로컬 전체 suite, 로컬 캐시로 빌드한 Windows ZIP의 번들 CLI 및 WPF, 같은 소스 SHA의 원격 `Verify`를 아래 기준으로 검증한다. 실제 결과를 `VALIDATION.md`에 기록하고 `feat: connect the v2 gate to Windows and Verify`로 커밋한다.

## 최종 인수표

| 검증 | 실행과 관측 | 통과 기준 |
| --- | --- | --- |
| 구버전 호환 | `python -m unittest discover -s tests -v`, 기존 `insurance-demo` 검사와 데모 비교 | 전체 종료 `0`. 결과 건수·건너뜀 사유를 기록하고 v1 비교·보고서 필드를 보존한다. |
| v2 오프라인 CLI | 임시 합성 정상·FAIL·NOT_RUN 입력에 `python -m insuredatagate check --json --contract <path> --contract-sha256 <digest> -- <manifest>` 실행 후 스냅샷 재검사 export | 정상 `0`, 게이트 차단 `1`, 구문/출력 오류 `2`. 실패에서 새 export 없음. 원문은 감사 출력에서 검출되지 않고, 표준 출력과 저장 JSON을 디코딩한 내용이 일치한다. |
| Windows 파일·활성 상태 | 한글/공백 경로·UTF-8/CRLF, 실제 junction, symlink 가능성, 기존 출력, `python scripts/build_windows_app.py --output <new-zip>`로 만든 ZIP 내 CLI 및 WPF 확인 | 파일 읽기와 새로 쓰기 경계가 지켜진다. 저장·위조·취소·이전 검사의 PASS는 export를 활성화할 수 없다. Windows SDK·로컬 캐시나 symlink 권한이 없으면 실제 미실행으로 기록한다. |
| 원격 `Verify` | Ubuntu 3.11–3.14·Windows 3.12의 전체 회귀, Windows 파서 검사, 기존 package/browser 확인 | 실제 실행 링크, 완료 상태, 커밋 SHA·환경·스킵을 남긴다. 합성 데이터 검사 중 원문 출력과 새 원문 아티팩트가 없어야 한다. |
