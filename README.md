# InsureDataGate

**합성 보험 AI 평가 데이터셋의 무결성, 개인정보 마스킹, 데이터 계약을 출고 전에 검사하는 오프라인 도구입니다.**

[Windows 앱 사용법](docs/windows-app.md) · [합성 데이터로 따라 하기](examples/gate-demo/README.md) · [설계서](docs/INSUREDATAGATE_V2_DESIGN.md) · [검증 기록](VALIDATION.md)

[![검증 CI](https://github.com/KIMJINWOO0548/InsureDataGate/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/KIMJINWOO0548/InsureDataGate/actions/workflows/ci.yml?query=branch%3Amain)

## 12초 데모 · 무엇이 내보내기를 막았을까요?

<a href="docs/media/insuredatagate-stageshow.mp4">
  <picture>
    <source media="(max-width: 520px)" srcset="docs/media/insuredatagate-compact.png">
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/media/insuredatagate-stageshow.png">
    <img src="docs/media/insuredatagate-stageshow.gif" width="800" alt="합성 사례 30건에서 선택 열 추가는 정보로 표시되고, 접수 경로가 비어 있는 비율이 0%에서 10%로 증가해 출고가 보류됩니다.">
  </picture>
</a>

[MP4 영상](docs/media/insuredatagate-stageshow.mp4) · [정지 화면](docs/media/insuredatagate-stageshow.png) · [모바일 요약](docs/media/insuredatagate-compact.png) · [Stageshow 원본](demo/stageshow/GateDemo.tsx) · [재생성 방법](demo/stageshow/REHEARSAL.md)

오프라인으로 보려면 저장소를 내려받고 [demo/stageshow/preview.html](demo/stageshow/preview.html)을 브라우저에서 여세요. 영상을 멈추거나 원하는 시점으로 이동할 수 있고, 아래에 단계별 설명이 있습니다.

영상은 [Stageshow](https://benji.org/stageshow)로 Windows 앱의 검사 과정을 재구성했습니다. `contrast.json`을 기준으로 합성 사례 30건을 검사합니다. 선택 열 추가는 허용되지만, 접수 경로의 NULL 비율이 **10%p 증가**해 내보내기가 차단됩니다. [실제 앱의 검사 결과](docs/images/workspace-spike.png)에서도 같은 수치를 확인할 수 있습니다.

## 주요 기능

- **검사** · 파일의 SHA-256, 출처·검수 선언, 사례와 정답 파일의 분리, 학습·검증·시험 분할의 격리를 확인합니다.
- **비교** · 사례 자체의 변경과 출처 변경으로 영향을 받는 사례를 분리해 분할별로 보여 줍니다. [검토 화면 설계](replica/20261106-depth/recon.md) · [검증 결과와 한계](replica/20261106-depth/verification.md)
- **확인과 기록** · HTML 보고서에서 유형별 검사 항목과 해당 위치를 오갈 수 있습니다. 항목 수는 고유 사례 수나 심각도를 뜻하지 않습니다. `release-index`에는 검사한 파일 해시와 본문을 제외한 출처 이력이 남습니다. [HTML 검증 기록](replica/20261106/recon.md) · [릴리스 색인](docs/RELEASE_INDEX.md)

모든 예시와 신원은 합성 자료입니다. 출처 사용 권리와 정답의 정확성은 사람이 별도로 검토합니다.

## v2 출고 검토

[실습 폴더](examples/gate-demo/README.md)에서 계약 파일과 해당 SHA-256을 확인하고 [새 검사 화면](docs/images/workspace-start.png)에서 `manifest.json`을 엽니다. 두 번째 기준으로 바꿀 때는 **새 검사**를 눌러 계약과 해시를 모두 교체합니다. Windows ZIP에도 같은 실습이 들어 있습니다.

| 계약 | 기준 NULL | 후보 NULL | 증가 폭 | 실제 앱 화면 |
|---|---:|---:|---:|---|
| `contract.json` | 2 / 30 | 3 / 30 | 약 3.33%p | [PASS · 선택 열 추가](docs/images/workspace-pass.png) |
| `contrast.json` | 0 / 30 | 3 / 30 | 10%p | [BLOCK · NULL 비율 급증](docs/images/workspace-spike.png) |

- **차단 원인 확인** · [Windows 앱](docs/windows-app.md)에서 한국어 규칙명을 검색합니다. 개인정보 탐지 집계가 있으면 `Ctrl+I`로 유형별 건수와 기록된 위치를 확인합니다. [모바일 보고서](docs/images/gate-types-detail.png)에서는 위치를 펼쳐 마스킹 토큰과 행을 볼 수 있습니다.
- **진단 범위** · 무결성, 개인정보 보호, 데이터 계약의 검사 상태를 구분합니다. 최대 200건의 위치만 표시해도 전체 발생 건수를 유지합니다. v2 보고서에는 원문·데이터셋 ID·파일 경로를 표시하지 않습니다.
- **재검사 비교** · 같은 매니페스트와 계약으로 `F5`를 누른 뒤 `Ctrl+D`로 직전 검사와 비교합니다. 별도의 [개인정보 실습 화면](docs/images/workspace-types.png)에서는 총 300건을 유지하면서 이메일이 사라지고 휴대전화번호가 새로 나타납니다. [유형별 집계](docs/PII_BREAKDOWN.md) · [두 릴리스 비교 명령](docs/GATE_RECHECK.md) · [모바일 비교 화면](docs/images/gate-types-mobile.png)
- **실행 범위** · v2는 `check`, `compare-gates`, `export-inputs`에서 사용합니다. 기존 `compare`, `review`와 `insurance-demo-v2` 예제는 v1 매니페스트용입니다. [v2 설계](docs/INSUREDATAGATE_V2_DESIGN.md)와 [검토 흐름과 통과 조건](docs/V2_RELEASE_REVIEW.md)에 제한 사항을 기록했습니다.

## 빠른 시작

Python 3.11 이상이 필요합니다. 실행 시 외부 의존성과 네트워크 연결은 없습니다. 소스에서 설치할 때는 빌드 도구 setuptools가 필요하며 pip가 내려받을 수 있습니다.

Windows PowerShell에서 실행합니다.

```powershell
git clone https://github.com/KIMJINWOO0548/InsureDataGate.git
cd InsureDataGate
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\insuredatagate.exe check examples/insurance-demo/manifest.json
.\.venv\Scripts\insuredatagate.exe check examples/insurance-demo/manifest.json --json
.\.venv\Scripts\insuredatagate.exe review examples/insurance-demo/manifest.json examples/insurance-demo-v2/manifest.json --html .\release-review.html
.\.venv\Scripts\insuredatagate.exe export-inputs examples/insurance-demo/manifest.json --output .\demo-inputs.jsonl
```

macOS와 Linux에서 실행합니다.

```sh
git clone https://github.com/KIMJINWOO0548/InsureDataGate.git
cd InsureDataGate
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/insuredatagate check examples/insurance-demo/manifest.json
.venv/bin/insuredatagate check examples/insurance-demo/manifest.json --json
.venv/bin/insuredatagate review examples/insurance-demo/manifest.json examples/insurance-demo-v2/manifest.json --html ./release-review.html
.venv/bin/insuredatagate export-inputs examples/insurance-demo/manifest.json --output ./demo-inputs.jsonl
```

`check`, `compare`, `review`는 요약을 출력하고 `--json`은 JSON 보고서를 stdout에 출력합니다. `--report NEW_JSON` 또는 `--html NEW_HTML` 중 하나로 새 파일을 만들 수 있습니다. `compare --json`은 기존 비교 v1 계약을 유지하고, `review --json`은 명시적인 `insuredatagate.review.v1` 스키마를 사용합니다. HTML은 파일을 열면 바로 읽을 수 있으며 서버·JavaScript·외부 폰트가 없습니다. 출력 경로가 이미 존재하면 덮어쓰지 않습니다. 일반적인 write/close/interrupt 실패 때 생성한 파일을 정리합니다. `export-inputs`는 검증 성공 후 모든 참조 파일을 재확인하고 사례 ID, 입력, 출처 ID만 내보냅니다.

| 상황 | 결과 |
| --- | --- |
| 서식·레코드 순서·경로만 변경 | 내용 동일; 의미적 hash 유지 |
| 입력·정답·출처·검수 선언 변경 | ID와 변경 필드 표시; 검토 필요 |
| 내용이 바뀌었는데 버전 재사용 | BLOCK / VERSION_REUSED |
| 한쪽 데이터셋이 잘못됐거나 읽히지 않음 | BLOCK; diff 미제공, 변경 없음으로 표시하지 않음 |
| PASS 뒤 참조 파일 변경·누락 | 내보내기/비교 차단 |

예제 결과: [사례·출처 검토 workspace](docs/examples/review-workspace.html), [기존 비교 보고서 HTML](docs/examples/release-review.html), [단일 검사 HTML](docs/examples/validation-review.html). GitHub에서는 파일을 내려받아 브라우저로 열 수 있습니다. 보고서의 metadata와 상대 경로는 공유 전에 검토하세요.

![실제 0.3 릴리스 검토 화면, 1440픽셀](docs/images/release-review-desktop.png)

[375px 모바일 첫 화면](docs/images/release-review-mobile.png). 실제 합성 예제와 native HTML 검토 흐름을 캡처했습니다. 도구 0.3 버전과 예제 데이터셋 0.1/0.2 버전은 별개입니다. [0.2 화면](docs/evidence/0.2.0/browser-ci-final/changed-390x844.png)은 과거 증거로 보존합니다.

설치 없이 오프라인으로 실행하려면 Windows에서 `$env:PYTHONPATH = "$PWD\src"`를 지정한 뒤 `py -3.12 -m insuredatagate check examples/insurance-demo/manifest.json`을 실행하세요. Unix에서는 `PYTHONPATH=src python3 -m insuredatagate check examples/insurance-demo/manifest.json`입니다.

```mermaid
flowchart LR
    M[Manifest + 파일 해시] --> V[경로·출처·검수·분할 검사]
    C[사례 JSONL] --> V
    G[분리된 정답 JSONL] --> V
    V --> R[PASS / BLOCK 보고서]
    R -->|PASS| E[허용된 모델 입력만 export]
```

## 종료 코드

- `0`: 검사 또는 내보내기 성공
- `1`: 데이터가 차단됨 (예: 잘못된 manifest, 해시 불일치, split 누출, 미승인 선언)
- `2`: 명령행 또는 출력 파일 I/O 오류

오류 진단은 입력 사례·정답 내용을 출력하지 않습니다. PASS는 로컬 선언과 파일 일관성 검사를 통과했다는 뜻이며 독립 인증이나 법률 검토가 아닙니다.

## 데모 파일

[데모 manifest](examples/insurance-demo/manifest.json)는 [출처 규칙](examples/insurance-demo/sources/rules.txt), [사례](examples/insurance-demo/cases.jsonl), [분리된 정답](examples/insurance-demo/gold.jsonl)을 SHA-256으로 고정합니다. 여섯 개의 허구 사례가 train, validation, test에 나뉘어 있습니다. [별도 v2 예제](examples/insurance-demo-v2/manifest.json)는 입력 1건·정답 1건·출처 파일의 명시적 합성 수정본이며 원래 데이터는 보존합니다. 형식 설명은 [docs/FORMAT.md](docs/FORMAT.md), 기존 계약은 [docs/CONTRACT.md](docs/CONTRACT.md), 0.2 확장은 [QUALITY_UPGRADE.md](docs/QUALITY_UPGRADE.md), 새 검토 스키마와 흐름은 [REVIEW_WORKSPACE.md](docs/REVIEW_WORKSPACE.md)를 참고하세요.

[합성 공시 추출 예제](docs/DISCLOSURE_EXAMPLE.md)는 같은 manifest·CLI 계약으로 기간·통화·금액 단위·연결/별도 구분을 다룹니다. 한 데이터셋의 두 릴리스를 검사·비교한 뒤 허용된 모델 입력만 내보내는 예시이며, 실제 공시 분석 정확도·투자 판단·규제 준수 인증을 제공하지 않습니다. 기존 보험 예제는 그대로 보존합니다.

## 범위와 한계

이 도구는 오프라인 데이터셋 검사기입니다. 네트워크로 출처를 조회하지 않고 라이선스, 승인자, 검토자 신원을 인증하지 않습니다. 의미가 비슷한 문장이나 선언되지 않은 그룹 관계에 의한 누출, 자연어 입력 안에 숨은 정답을 판별하지 못합니다. 보험 인수·지급·청구 판단을 하지 않으며 운영 승인, 법률 자문, 규제 준수 인증을 제공하지 않습니다.

## 개발과 검증

```sh
python -m unittest discover -s tests -v
```

Windows x64/Python 3.12에서 선택적 화면 검증을 재현하려면 설치된 Chrome과 별도 개발 환경이 필요합니다. 이 의존성은 CLI 실행·wheel에 포함되지 않습니다.

```powershell
py -3.12 -m venv .runtime/browser-env
.\.runtime\browser-env\Scripts\python.exe -m pip install --require-hashes -r requirements-browser.lock
.\.runtime\browser-env\Scripts\python.exe scripts/check_report_browser.py
.\.runtime\browser-env\Scripts\python.exe scripts/check_gate_browser.py
```

배포물 검사는 별도 환경에서 `requirements-build.lock`을 `pip install --require-hashes -r requirements-build.lock`으로 설치한 뒤 `python scripts/check_distribution.py`로 실행합니다. CI에서는 선택적 Playwright 의존성도 hash로 고정하고 고립된 Chromium으로 같은 화면 회귀를 실행합니다. UI 출처·라이선스·채택 범위는 [UI_REFERENCES.md](docs/UI_REFERENCES.md)에 기록했습니다.

[요구사항·인수 기준](docs/REQUIREMENTS.md), [0.1 구현 계획](docs/superpowers/plans/2026-11-01-insuredatagate.md), [0.2 구현 계획](docs/superpowers/plans/2026-11-01-release-review.md), [0.3 구현 계획](docs/superpowers/plans/2026-11-01-review-workspace.md), [실제 검증 기록](VALIDATION.md), [도구 사용 기록](docs/TOOLING.md)을 공개합니다. CaseProof에서 다루는 출처·정답 분리와 증거 원칙을 참고해 독립적으로 작성했으며 기존 API나 DB에 의존하지 않습니다. 코드와 예제는 [Apache-2.0](LICENSE)으로 제공합니다.

### 선택 기능 · 합성 공시 주석 검토

```bash
insuredatagate review-facts examples/disclosure-demo/manifest.json --profile disclosure-facts.v1 --json
```

이 오프라인 프로필은 정해진 주석 필드를 검사한 입력 선언과 대조합니다. 근거 구간의 해시와 함께 지지·충돌·판단 유보 결과를 반환합니다. 일반 검사와 내보내기 명령도 같은 방식으로 사용할 수 있습니다. [입력 형식, 결과 보고서와 한계](docs/FACT_REVIEW.md)
