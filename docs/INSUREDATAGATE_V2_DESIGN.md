# InsureDataGate v2 금융 데이터 품질 및 보안 게이트 설계

후속 구현으로 [재검사와 두 릴리스의 차이](GATE_RECHECK.md)를 추가했다. `compare-gates`는 두 v2 매니페스트를 같은 기준으로 재검사한다. 기존 v1의 `compare`와 `review` 명령은 그대로 유지한다. [검증 기록](../VALIDATION.md)에서 각 구현 단계의 실행 범위와 제약을 확인할 수 있다.

상태는 제안이다. 기준 소스는 2026-12-07에 확인한 `main`의 `d13944e`와 패키지 `0.3.0`이다. 아래 CLI, 데이터 계약, 임계값, 마스크 형식은 구현을 위한 제안이다.

## 목적과 현재 동작

합성 보험 평가 데이터셋의 릴리스 전에 두 가지를 확인한다. 주민등록번호·계좌번호·카드번호·휴대전화번호·이메일의 미마스킹 값은 PII 게이트에서 차단한다. 데이터 계약 게이트는 검토된 기준 스냅샷과 비교해 스키마 호환성과 NULL 비율을 확인한다. 운영 범위는 합성 데이터와 Python 3.11+ 표준 라이브러리 기반 오프라인 검사다. `PASS`는 실행한 로컬 규칙의 통과를 의미한다. `synthetic: true`, 검토자, 권리 정보는 입력 선언이다. 패턴 범위 밖 식별자와 간접 식별자 조합의 재식별 위험은 이 판정의 범위 밖이다. [현행 계약](CONTRACT.md) · [NIST SP 800-188](https://csrc.nist.gov/pubs/sp/800/188/final)

| 현재 진입점 | 확인한 동작 | v2 연결점 |
| --- | --- | --- |
| [`validator.py`](../src/insuredatagate/validator.py) | `verify()`가 매니페스트, 참조 파일 해시, UTF-8, 사례·정답 구조, 권리 선언과 분할 격리를 검사한다. 매니페스트와 사례·정답의 키 집합이 고정되어 있고 `issues`가 하나라도 있으면 `BLOCK`이다. | 공통 검증에 정책을 추가한다. 새 매니페스트에만 컬럼 선언과 확장 데이터 영역을 도입한다. |
| [`cli.py`](../src/insuredatagate/cli.py), [`comparison.py`](../src/insuredatagate/comparison.py) | 검사·내보내기·비교·검토가 `verify()`를 사용한다. `read_snapshot()`은 정확한 v1 보고서와 전체 파일 인벤토리를 대조한다. 내보내기는 `case_id`, `input`, `source_ids`만 쓴다. 비교는 두 릴리스의 레코드 변경을 계산한다. | v2 검사와 내보내기는 같은 게이트를 사용한다. 원본 재확인에 필요한 경로는 내부 문맥에만 두고, 컬럼 변경은 데이터 계약에서 직접 비교한다. |
| [Windows 앱](../desktop/InsureDataGate.Desktop/ReviewWindow.xaml.cs) | ZIP에 포함된 Python으로 `check --json`을 실행하고 `report.v1`을 읽는다. 저장된 보고서는 열람용이다. 라이브 `PASS`에서만 매니페스트 SHA-256을 전달해 재검사한 뒤 내보낸다. | v2 계약 선택과 안전한 v2 보고서 표시를 추가한다. 내보내기는 매니페스트와 계약을 모두 고정한다. |
| [`Verify`](../.github/workflows/ci.yml) | 전체 `unittest`를 Ubuntu Python 3.11–3.14와 Windows Python 3.12에서 실행한다. 패키지·브라우저 검증은 별도 Ubuntu 작업이다. | 기존 테스트 검색 경로에 새 회귀 테스트를 추가한다. 저장소의 `insurance-demo-v2`는 기존 비교용 릴리스 예제로 사용한다. |

## 버전, 신뢰 경계와 실행 순서

- `insuredatagate.manifest.v1`은 기존 형식과 진입점을 유지한다. `insuredatagate.manifest.v2`는 v1 매니페스트의 필드에 `columns`를 추가한다. `columns`에는 `cases`, `gold`별 확장 컬럼 선언을 둔다. 각 사례·정답 행은 기존 필수 필드와 `attributes` 객체를 가진다. 추가 컬럼이 없는 테이블은 빈 선언과 빈 `attributes`를 사용한다. 원래 필수 필드의 삭제·타입 변경은 기존 구조 오류로 차단한다.
- `insuredatagate.contract.v1`은 현재 후보와 별도로 검토한 기준 스냅샷이다. 로컬 작업자는 검토된 파일과 그 SHA-256을 선택한다. 실제 릴리스 판정 자동화는 보호된 리비전의 실행 정의, 검사기, 스냅샷과 기대 해시를 사용한다. 후보 리비전에서는 입력 데이터만 읽으며 스크립트나 설정을 실행하지 않는다. `Verify`의 PR 테스트는 후보 코드에 대한 회귀 검증이다. 기준의 누락, 읽기 실패, 해시·데이터셋 식별자·정책 버전 불일치는 `BLOCK`이다. 첫 기준과 이후의 기준 변경은 별도 검토에서 작성·고정하고, `check` 및 `export-inputs`는 기준 파일을 읽기만 한다.
- `check`와 `export-inputs`에 `--contract PATH --contract-sha256 SHA256`를 추가한다. 두 옵션 중 하나가 등장하면 v2 모드를 고정하며, v1 후보·형식이 잘못된 후보·옵션 한쪽 누락도 레거시 검사로 전환하지 않는다. 명시적인 v2 매니페스트에 계약 인자가 없으면 차단한다. v2 최초 범위는 공통 검사·내보내기와 그 보고서다. `compare`, `review*`, `release-index`, `verify-index`는 v2 후보를 만나면 고정 코드 `V2_COMMAND_UNSUPPORTED`와 종료 코드 `1`을 반환한다. 기존 보고서 생성에 진입하기 전에 검사해 비교 상대나 외부 검토 파일의 메타데이터도 출력하지 않는다.
- 라이브러리는 `verify(manifest_path, *, contract_path=None, expected_contract_sha256=None) -> dict`를 제안한다. 명시적 v2 실행에서는 매니페스트가 읽히지 않거나 형식이 틀려도 안전한 `report.v2`를 반환해 JSON과 HTML을 생성할 수 있다. 흐름은 안전한 로컬 파일 읽기와 해시 확인 → strict JSON/JSONL 및 기존 무결성 검사 → 읽고 해시를 확인한 범위의 PII 순회와 계약 비교 → 안전한 판정 생성 순서다. 일부 참조가 불량이어도 다른 파일에서 확인한 PII는 기록한다. 파싱 실패, 누락 또는 자원 한도로 필수 범위를 다 못 보면 `NOT_RUN`과 `CHECK_NOT_RUN`을 남기고 전체를 차단한다. 확인한 실패가 있는 게이트는 `FAIL`을 유지하고 미완료 범위를 별도로 기록한다. 불완전한 행에서 컬럼 삭제나 NULL 비율을 추정하지 않는다.
- v2 `verify()` 내부의 검증 문맥은 매니페스트, 기준, 참조 파일의 실제 경로와 관찰 해시를 보유한다. 공개 보고서를 재읽기의 입력으로 사용하지 않는다. 내보내기는 현재 파일에 대해 같은 전체 게이트를 다시 실행한다. 쓰기 직전 `safe_read()`를 사용해 매니페스트·기준·모든 source·cases·gold의 바이트를 관찰 해시와 대조하고, 이때 확인한 cases 바이트만 내보낸다. 불일치 시 `SNAPSHOT_CHANGED`로 차단한다. 독점 생성과 생성 중 오류 정리를 유지한다. 현재 파일시스템 계약과 같이 적대적 동시 교체와 하드 링크는 보장 범위 밖이다. [검증 후 재읽기 계약](QUALITY_UPGRADE.md)

## PII 탐지와 마스킹 검증

### 입력 범위와 후보 생성

매니페스트 및 계약의 문자열 키·메타데이터·상대 파일명, cases/gold의 속성명과 모든 값, `input`·`expected` 자유 텍스트, 참조된 UTF-8 source 본문을 검사한다. 예를 들어 `case_id`나 `reviewed_by` 역시 입력이다. 구조 검사가 실패한 행이라도 strict 파싱에 성공했으면 확인 가능한 문자열과 키를 순회한다. 숫자형 토큰은 정밀도 손실과 선행 문자 변형을 피하도록 JSON 원래 표기를 검사하며, 한 정수 토큰의 숫자열을 빠뜨리지 않는다. bool·NULL·소수점·지수 표기를 정수 식별번호로 재조합하지 않는다. 형식이 맞는 선언 해시와 고정 열거값만 검사 대상에서 제외한다.

표준 라이브러리로 셀 또는 텍스트 줄마다 경계가 있는 후보를 뽑는다. JSON 이스케이프는 파싱 후 비교하고, 전각 숫자·기호와 명시한 공백·하이픈 변형만 탐지용 문자열에서 대응시킨다. 행·셀·줄 사이의 숫자는 이어 붙이지 않는다. 경계, 후보 길이, 반복이 제한된 고정 규칙으로 전체 바이트 한도 안에서 끝까지 검사한다. 중첩·토큰 한도를 초과하면 해당 범위를 미완료로 표시한다. 정규화 결과와 원본은 디스크에 필사하지 않는다. [Unicode UAX #15](https://www.unicode.org/reports/tr15/) · [Presidio 규칙·문맥 접근](https://microsoft.github.io/presidio/supported_entities/)

| 유형 | 차단하는 원문 패턴과 문맥 | 오탐 및 탐지 범위 |
| --- | --- | --- |
| 주민등록번호 `KR_RRN` | 경계가 있는 `6자리 + 선택 하이픈 + 7자리`. 뒷자리 첫 숫자 `1–4`에 해당하는 세기로 앞의 생년월일을 달력 검증한다. 주민등록번호로 선언된 필드는 마스크 형식을 독립적으로 검사한다. | 날짜가 성립하는지 재현 가능하게 판단한다. 발급 연도나 오늘 날짜 조회, 구식 체크섬·지역코드 필수 조건은 두지 않는다. 외국인등록번호 등은 이번 규칙의 범위 밖이다. [행정안전부 발표](https://www.mois.go.kr/frt/bbs/type010/commonSelectBoardArticle.do?bbsId=BBSMSTR_000000000008&nttId=74731) · [2020년 적용 안내](https://www.korea.kr/news/policyNewsView.do?newsId=148872723) |
| 계좌번호 `KR_ACCOUNT` | 구조화 컬럼의 정확한 별칭(`account_no`, `account_num`, `bank_account`)과, 자유 텍스트에서 `계좌번호:`처럼 바로 뒤 값을 지정하는 문맥을 사용한다. 자유 텍스트의 초기 후보 범위는 허용 구분자를 사이에 둔 8–20자리 숫자열이다. 명시된 계좌 컬럼에는 길이와 상관없이 마스크 계약을 적용한다. | 이 길이 범위는 프로젝트의 탐지 설정이다. 문맥 없는 계좌 모양 숫자는 계좌로 확정하기 어렵다. 지정된 결제·계좌 문맥 밖에서는 그룹형 후보만 `PII_SUSPECTED`로 기록하고 단순 금액·주문 ID·연속 숫자 전체를 계좌로 분류하지 않는다. [금융결제원 계좌 API](https://developers.kftc.or.kr/dev/openapi/open-banking/account) |
| 카드번호 `PAN` | 경계가 있는 13–19자리 연속 숫자와 지원하는 그룹 표기(예를 들어 4-4-4-4, 4-6-5)를 후보로 삼아 구분자를 제거하고 Luhn을 적용한다. `카드번호:`처럼 직접 지정한 문맥의 지원 길이 원문 및 카드 분류 컬럼의 비마스크 값도 차단한다. | Luhn은 발급 여부와 관계없는 형식 검사다. 같은 줄에 나열된 금액이나 날짜를 임의로 이어 붙이지 않는다. Luhn에 실패한 자유 텍스트 후보의 판정과 카드 문맥의 판정을 각각 테스트한다. [Presidio 카드 탐지 소스](https://github.com/data-privacy-stack/presidio/blob/main/presidio-analyzer/presidio_analyzer/predefined_recognizers/generic/credit_card_recognizer.py) |
| 휴대전화 `KR_MOBILE` | `010` 또는 `+82 10` 뒤 4자리·4자리. 붙여 쓰기와 지원 공백·하이픈 표기를 탐지한다. | 동일 지역의 유선·내선, 과거 `01X`, 다른 국가 번호는 초기 규칙 범위 밖이다. [전기통신번호관리세칙](https://www.law.go.kr/LSW/admRulLsInfoP.do?admRulSeq=2100000206775) · [ITU 국가번호](https://www.itu.int/ITU-T/inr/nnp/index.html) |
| 이메일 `EMAIL` | 경계가 있는 일반 로컬파트(점·플러스 포함), `@`, 점으로 구분된 ASCII 도메인 레이블 또는 Punycode 형태를 탐지한다. | 인용된 로컬파트·리터럴 도메인·국제화 로컬파트는 초기 규칙 범위 밖이다. DNS·MX·발송 검증은 오프라인 동작에 포함되지 않는다. [RFC 5322 §3.4.1](https://www.rfc-editor.org/rfc/rfc5322#section-3.4.1) |

### 판정과 수정 경로

- `pii_kind`로 분류하거나 정확한 민감 별칭과 일치한 컬럼은 `string`으로 선언하고 비NULL 셀 전체에 지정 유형의 리터럴 마스크만 허용한다. 계좌 외 초기 별칭은 `rrn`, `resident_registration_number`, `card_number`, `pan`, `mobile`, `mobile_number`, `email`, `email_address`다. 명시한 유형이 별칭이나 기준의 민감 분류와 다르면 차단한다. 초기 형식은 `[REDACTED:KR_RRN]`, `[REDACTED:KR_ACCOUNT]`, `[REDACTED:PAN]`, `[REDACTED:KR_MOBILE]`, `[REDACTED:EMAIL]`이다. NULL은 계약에서 `nullable`인 경우 허용하며 NULL 비율에 집계한다. 일부 자리, 원 이메일 도메인, 별표 일부 삽입, 다른 유형 토큰, 빈 값은 마스크로 인정하지 않는다. 화면상의 가림과 입력 데이터에서 원문을 제거하는 작업을 구별한다. [PCI SSC FAQ 1146](https://www.pcisecuritystandards.org/faqs/1146/)
- 자유 텍스트에 승인된 마스크가 섞여 있어도 나머지 문자열을 끝까지 검사한다. 확인된 원문은 `PII_UNMASKED`, 민감 필드의 마스크 위반은 `PII_MASK_INVALID`로 `FAIL`이다. 하나의 위치에 후보가 겹치면 문맥상 유형이 명확한 규칙, 패턴 검증이 있는 규칙, 범용 숫자 규칙 순으로 대표 항목을 정한다. 분류 중복 제거가 차단을 없애는 조건이 될 수 없다. 불확실한 계좌 후보에 한해 경고를 남기고, 범위 밖 패턴은 별도의 탐지 보장으로 표현하지 않는다. 강한 일치나 민감 필드 위반을 무효화하는 인라인 예외 또는 경로 허용 목록은 제공하지 않는다.
- 수정은 데이터 작성 단계에서 합성 원문을 마스크로 치환한 새 버전을 만드는 방식으로 한다. 작업자가 검토한 변경의 참조 해시를 다시 고정한 뒤 검사한다. 검사기는 원본을 읽기만 하고 마스킹 결과 파일이나 후보값을 생성하지 않는다.

## 데이터 계약과 기준 스냅샷

후보 컬럼 선언은 테이블과 이름으로 비교한다. 컬럼 이름은 소문자 ASCII 식별자로 제한하고 순서를 무시한다. 선언은 `type`, `nullable`, `pii_kind`를 가진다. `type`은 `string`, `integer`, `number`, `boolean`이며 컬럼당 JSON 스칼라 한 종류를 사용한다. `number`에는 유한한 JSON 숫자, `integer`에는 정수 토큰만 허용한다. bool과 숫자 문자열은 숫자로 변환하지 않는다. `pii_kind`는 위의 다섯 유형 또는 `null`이다. 각 `attributes`에는 그 테이블에 선언한 컬럼의 키가 모두 있어야 한다. 객체·배열을 값으로 넣거나 선언하지 않은 키를 추가하면 차단한다. 초기 한도는 테이블당 확장 컬럼 64개다. v2의 확장은 `attributes`에 한정되며 내보내기 필드에는 포함되지 않는다. [Bitol Open Data Contract Standard](https://bitol.io/odcs/) · [Apache Avro Schema Resolution](https://avro.apache.org/docs/1.12.0/specification/#schema-resolution)

기준 스냅샷에는 형식과 정책 버전, `dataset_id`, 기준 릴리스 버전, 테이블별 전체 행 수, 컬럼 선언, 컬럼별 `null_count` 및 `max_null_bps`를 저장한다. 알려진 고정 키, 식별자 길이와 정수형 `1 ≤ row_count ≤ 10000`, `0 ≤ null_count ≤ row_count`, `0 ≤ max_null_bps ≤ 10000`을 검증한다. `nullable: false`의 NULL 개수와 상한은 0이다. 기준 아티팩트는 승인된 합성 릴리스의 완전한 집계에서 작성하며 행 예시나 값 목록을 포함하지 않는다. 기준 NULL 비율이 자체 상한을 넘으면 기준 오류로 차단한다.

| 관측 결과 | 판정과 코드 |
| --- | --- |
| 기존 확장 컬럼 삭제·이름 변경 | Breaking `FAIL` · `CONTRACT_COLUMN_REMOVED`. 이름 변경은 삭제와 추가로 판정한다. |
| 기존 컬럼 선언 타입·NULL 허용 여부·PII 분류 변경 | Breaking `FAIL` · `CONTRACT_COLUMN_CHANGED`. `integer → number`도 선언 타입 변경이다. |
| 타입 불일치, NULL 금지 위반, 개별 행의 키 누락·미선언 키 | `FAIL` · `CONTRACT_VALUE_TYPE`, `CONTRACT_NULL_REQUIRED`, `CONTRACT_ROW_SHAPE`. 개별 키 누락은 컬럼 삭제나 JSON `null`로 계산하지 않는다. |
| 기존 컬럼을 건드리지 않은 nullable 컬럼 추가 | `CONTRACT_COLUMN_ADDED` 정보 이벤트. 각 행의 키, 타입·마스크 검사를 통과하면 호환이다. 새 컬럼이 non-nullable이면 `CONTRACT_REQUIRED_ADDED`로 차단한다. |
| 기존 nullable 컬럼의 NULL 상한 초과 또는 NULL 비율 급증 | Breaking `FAIL` · `CONTRACT_NULL_CAP` 또는 `CONTRACT_NULL_SPIKE`. 호환 추가가 이 실패를 가리지 않는다. |
| 기준과 후보의 컬럼 선언 동일, 통계 기준 충족 | 계약 게이트 `PASS`. 선언 순서, 행 순서, NULL 비율 감소로 드리프트를 보고하지 않는다. |
| 표본 부족, 빈 테이블, 파싱·읽기 불완전 | 표본이 작으면 상대 비교만 `CONTRACT_LOW_SAMPLE` 정보로 남기고 절대 상한은 적용한다. 행이 0이거나 결과를 온전히 읽지 못하면 `CHECK_NOT_RUN`과 전체 `BLOCK`을 기록한다. |

NULL 비율의 분자는 JSON `null` 셀 수, 분모는 구조와 값 검사가 완전한 테이블의 전체 행 수다. 빈 문자열, 0, `false`, 마스크 토큰은 NULL에 넣지 않는다. 기존 컬럼은 후보 비율이 기준의 `max_null_bps`를 **초과**할 때 차단한다. 기준과 후보 모두 30행 이상이면 `후보 NULL 비율 − 기준 NULL 비율 ≥ 10%p`를 두 번째 차단 조건으로 적용한다. 예를 들어 30행 중 3건에서 6건이 되면 정확히 10%p 증가로 차단한다. 30행 미만에서도 절대 상한 및 non-nullable 위반은 차단한다. 신규 nullable 컬럼은 첫 비교에 상대 기준이 없으며, 기준으로 채택할 때 절대 상한을 명시한다. 계산은 정수 교차곱으로 수행하고 화면에서만 반올림한다. 30행과 10%p는 합성 픽스처로 보정할 초기 정책값이다. [Schelter 외, *Automating Large-Scale Data Quality Verification*, PVLDB 2018 §3](https://www.vldb.org/pvldb/vol11/p1781-schelter.pdf) · [Bitol 품질 지표](https://github.com/bitol-io/open-data-contract-standard/blob/dev/docs/data-quality.md)

## 보고서와 감사 로그

`insuredatagate.report.v2`는 `schema_version`, `status`, 게이트별 `checks`, 정렬한 `events`, 제한 전 규칙별 `counts`, `omitted_events`, `manifest_sha256`, `contract_sha256`, `policy_version`을 담는다. `checks`에는 기존 무결성 검사 `integrity`와 새 게이트 `pii`, `contract`의 상태가 각각 있으며, 상태 값은 `PASS`·`FAIL`·`NOT_RUN`이다. 필수 게이트 하나라도 `FAIL` 또는 `NOT_RUN`이면 최상위 `BLOCK`과 종료 코드 `1`이다. 정보·경고만 있고 모든 필수 게이트가 통과하면 `PASS/0`, 인수 구문·출력 오류는 `2`다. 기존 보고서 v1에 정보 항목을 섞지 않는다. v2 감사 로그는 보고서의 구조화된 `events`로 보존한다. 출력은 기존 `--report NEW_PATH` 또는 오프라인 `--html NEW_PATH`를 이용한다.

```json
{
  "gate": "PII",
  "code": "PII_UNMASKED",
  "severity": "FAIL",
  "kind": "EMAIL",
  "location": "cases[7].attributes[2]",
  "summary": "[REDACTED:EMAIL]"
}
```

- 위치는 고정 역할, 원본의 1부터 시작하는 행·줄 번호, 고정 코어 필드명 또는 검사기가 부여한 컬럼 순번으로 구성한다. 확장 컬럼 순번은 기준 또는 후보의 이름 정렬 순서로 재현한다. 계약 차이의 위치는 `baseline.cases.columns[2]`, `candidate.cases.columns[2]`처럼 출처를 붙인다. 미선언 키는 해당 행 내 정렬 순번으로 표시한다. JSON 키, 컬럼명, 파일명, 경로, ID, 수치 외의 후보 메타데이터는 위치에 삽입하지 않는다.
- 출력 경계는 허용된 코드·타입·좌표·집계·고정 마스크 토큰만 받아들인다. NULL 비교에는 기준·후보의 NULL 건수와 전체 행 수를 사용할 수 있다. 로그에 원문, 부분 자릿수, 매치 전후 문자열, 개별 값이나 본문 해시, 파서·OS 예외 전문을 담지 않는다. 검사를 통과한 구조화 매니페스트와 계약의 **파일** SHA-256만 라이브 내보내기 연결에 사용하며 `BLOCK` 보고서에서는 두 해시를 `null`로 표시한다. JSON/HTML·콘솔과 WPF는 같은 안전한 보고서에서 표시한다. CLI 인수 오류와 Windows 파일 열기 오류도 고정 문구로 반환한다. [OWASP Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)
- 게이트·규칙 코드·수치 위치 순으로 정렬하고 상세 위치는 보고서당 최대 200건까지만 기록한다. 모든 행을 검사하여 제한 전 건수와 생략 건수를 남기고, 늦게 발견된 실패도 최종 판정에 반영한다. 보고서에는 시각, 절대 경로, locale에 따라 달라지는 값이 없다. WPF에서 저장 v2 보고서를 열면 알려진 필드·열거값·좌표 문법·정수 범위를 검증하고, 코드로부터 문구를 재생성한다. 로드한 JSON 원문은 보관하거나 다시 저장하지 않는다. 저장 보고서의 외부 해시는 열람 화면에서 숨기며 라이브 상태에도 채택하지 않는다. 라이브 검사·저장 보고서·실패 상태의 표시 제목과 저장·내보내기 완료 문구에는 고정 문구를 사용한다.

## Windows 워크스페이스와 Verify CI

PowerShell의 기존 소스 실행 흐름에 계약 파일과 검토된 SHA-256을 함께 전달한다. 아래는 구현 후 사용할 예시다. `$baselineSha256`에는 후보와 독립적으로 고정한 64자리 해시를 전달한다. `$LASTEXITCODE`로 검사 결과를 확인한다.

```powershell
$env:PYTHONPATH = "$PWD\src"
$env:PYTHONUTF8 = '1'
python -m insuredatagate check --json --contract $baselinePath --contract-sha256 $baselineSha256 -- $manifestPath
```

- Windows 앱은 활성 계약 파일과 기대 해시를 입력받아 기존 번들 Python의 `ArgumentList`에 전달한다. UTF-8 표준 출력, 취소와 출력 크기 제한을 유지한다. `report.v2`의 두 게이트 판정과 마스킹 위치를 표시하고 `BLOCK`과 저장 보고서 열람에서는 내보내기 버튼을 비활성화한다. 라이브 v2 `PASS`에서 내보낼 때는 현재의 `--expected-manifest-sha256`에 계약 경로와 원래 기대 해시를 더해 검사를 다시 실행한다. 계약·매니페스트 선택, 재검사, 취소 시 기존 내보내기 상태를 폐기한다. 공백·한글 경로, UTF-8/CRLF, junction 거절, 기존 출력 보존을 소스 모드와 배포 ZIP에서 확인한다. [Windows 앱 사용 흐름](windows-app.md) · [.NET `ArgumentList`](https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.processstartinfo.argumentlist?view=net-10.0) · [Microsoft Windows junction 문서](https://learn.microsoft.com/en-us/windows/win32/fileio/hard-links-and-junctions#junctions)
- `Verify`의 기존 `tests` 매트릭스에 검색 가능한 `unittest`를 추가한다. `tests/helpers.py` 패턴에 따라 `TemporaryDirectory`에서 후보와 별도로 기준을 생성하고 실제 `python -m insuredatagate` 프로세스의 종료 코드, 안전한 JSON·HTML·stdout/stderr, 파일 생성 여부까지 검사한다. 실패를 기대하는 테스트는 `1`을 단언한다. 네트워크 연결 시도를 금지한 테스트에서도 동일한 로컬 게이트 판정을 검증한다. checkout·Python 준비·브라우저 준비와 오프라인 검사 실행은 검증 기록에서 구별한다. 기존 Windows Python 작업으로 CLI를 검증하고, 로컬 캐시로 빌드한 휴대용 WPF ZIP의 실행은 별도로 기록한다. [GitHub Actions 워크플로 문법](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idstepsshell)
- 이메일에는 `.invalid`, PAN에는 결제사가 공개한 테스트 벡터를 사용한다. 다른 숫자 유형은 확인된 테스트 전용 값 또는 할당 불가 표기를 사용한다. 일반 형식과 실제 미할당을 함께 보장하기 어려운 유형은 문법 규칙을 격리한 테스트와, 명시적 민감 컬럼의 마스크 실패를 검증하는 CLI 테스트를 함께 둔다. 운영 경로에는 테스트용 예외를 추가하지 않는다. 테스트 실패 메시지는 원문 대신 유형과 위치만 출력하며 합성 원문·임시 파일·v2 내보내기를 CI 아티팩트로 올리지 않는다. [RFC 2606 §2](https://www.rfc-editor.org/rfc/rfc2606#section-2) · [Stripe 테스트 카드](https://docs.stripe.com/testing#cards)
- 다섯 유형별로 명시적으로 라벨링한 합성 양성·음성 케이스에서 TP·FP·FN을 집계한다. 필수 회귀 픽스처의 FN·FP 허용치는 0이다. 검토할 경고는 예상 코드와 위치를 별도 단언한다. 테스트 기준을 충족한 범위와 아직 검증하지 않은 환경을 기록하고, 합성 회귀 점수를 실데이터 탐지 성능으로 사용하지 않는다. [Stubbs, Kotfila, Uzuner, 구조화 식별자 탐지 및 평가 연구, 2015](https://pmc.ncbi.nlm.nih.gov/articles/PMC4989908/)

설계 작성 시 Windows/Python 3.12.10에서 `PYTHONPATH=src`, `PYTHONUTF8=1`로 기존 `python -m unittest discover -s tests`를 실행했다. 199건 중 184건이 통과했고 15건을 건너뛰었으며 종료 코드는 `0`이었다. 아래 v2 인수 시험, Windows ZIP 실행과 원격 `Verify`는 구현 후에 확인할 항목이다.

## 단계별 구현 순서 및 인수 기준

| 순서 | 구현 범위 | 재현 가능한 통과 기준 | 오탐 방지 체크리스트 |
| --- | --- | --- | --- |
| 1 | v2 형식과 기준 스냅샷. 기존 검증기와 안전한 읽기 재사용 | 독립 실패 테스트를 먼저 작성한다. 계약 누락·위조 해시·불일치·junction·후보의 버전 다운그레이드에 `BLOCK/1`. 기존 v1 데모와 비교는 `0`. | [ ] 같은 컬럼의 선언 순서만 바꾸면 통과 [ ] Windows 경로와 보통 UTF-8을 안전 경로 오류로 오인하지 않음 |
| 2 | PII 규칙과 마스크 계약 | 다섯 유형별 양성은 `FAIL`을 기록하고 미마스킹 컬럼이 한 건이면 `BLOCK/1`. 모두 마스크된 유효 후보는 `0`. 완전한 검사가 불가능하면 `NOT_RUN`을 표시하고 차단. | [ ] 금액·계약 ID·정상 날짜·잘못된 생년월일·유선 번호 음성 검증 [ ] Luhn 실패와 카드 문맥을 따로 검증 [ ] 전각·JSON 이스케이프·값 경계·마스크 뒤 원문·키/파일명 누출 검증 |
| 3 | 데이터 계약 차이와 NULL 집계 | 삭제·타입 변경·NULL 급증은 각각 `1`. 합법적인 nullable 컬럼 추가는 정보 이벤트와 `0`. 10%p 직전·정확히·직후 및 절대 상한 정확히·초과를 단언. | [ ] `null`·누락·빈 문자열·0·`false` 구분 [ ] 29/30행 및 0행 검증 [ ] 이름 변경을 단순 추가로 통과시키지 않음 [ ] 추가와 실패가 공존해도 차단 |
| 4 | 안전한 보고서·감사 로그·CLI 내보내기 연동 | 파서 오류·출력 경로 오류·200건 이후의 발견을 포함해 stdout/stderr·JSON·HTML에 합성 원문과 그 정규화 형태가 없음. 기준 또는 참조 변경 시 새 export 없음. 기존 파일은 바이트 단위로 동일. | [ ] 위치는 역할·행·순번만 포함 [ ] 상세 제한 뒤 집계와 `BLOCK` 유지 [ ] v2 미지원 명령이 기존 보고서를 만들지 않음 [ ] `PASS` export의 키는 기존 3개만 포함 |
| 5 | Windows 앱 및 `Verify` 합성 회귀 | 로컬 `python -m unittest discover -s tests -v`와 원격 `Verify`의 기존 5개 매트릭스 항목을 각각 확인. Windows ZIP의 검사·저장·재열람·취소·재검사 후 내보내기 결과와 실제 CI 실행 링크·커밋을 기록. | [ ] 동일 입력의 양 플랫폼 판정·요약 일치 [ ] 저장 보고서와 무효화된 라이브 결과의 내보내기 불가 [ ] 실행하지 못한 symlink·ZIP 검사와 원격 상태를 명시 [ ] CI 로그·아티팩트의 원문 부재 확인 |
