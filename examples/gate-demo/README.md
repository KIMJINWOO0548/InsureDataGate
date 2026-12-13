# 합성 보험 문서 안내소 · v2 검사 실습

매니페스트 하나로 통과와 차단을 재현합니다. 후보에는 가상의 문서 접수 안내 사례 30건이 있습니다. 학습용 20건, 검증용 5건, 시험용 5건입니다. 주민등록번호·계좌번호·카드번호·휴대전화번호·이메일 컬럼은 처음부터 유형별 마스크 토큰만 담았습니다.

이 폴더의 `manifest.json`은 `insuredatagate.manifest.v2`를 사용합니다. 옆 폴더 `insurance-demo-v2`의 `v2`는 기존 v1 형식을 유지한 두 번째 데이터 릴리스를 뜻합니다.

## Windows 앱에서 확인하기

1. 이 폴더의 `contract.json`을 계약 파일로 선택합니다. 아래 첫 번째 SHA-256을 **기대 SHA-256**에 붙여 넣고 `manifest.json`을 엽니다.
2. **PASS**와 `CONTRACT_COLUMN_ADDED` 1건을 확인합니다. 새 컬럼 `document_count`는 NULL을 허용하므로 정보만 표시됩니다.
3. 첫 결과를 보관하려면 새 이름으로 저장합니다. 상단의 **새 검사**를 누르고 `contrast.json`을 선택합니다. 이전 해시를 두 번째 SHA-256으로 바꾼 뒤 같은 `manifest.json`을 엽니다. 입력 중에 보이는 **형식 확인됨**은 검사 전 형식 검사만 통과했다는 뜻입니다.
4. **출고 보류**와 `BLOCK`을 확인합니다. **선택 열 추가**는 정보입니다. **NULL 비율 급증**을 선택하면 기준 0건과 후보 3건의 차이가 표시됩니다. `CONTRACT_NULL_SPIKE`가 내보내기를 막습니다.

두 검사는 후보가 같고 기준 계약만 다릅니다. `F5`는 같은 계약으로 현재 매니페스트를 재검사할 때 사용합니다. `Ctrl+D`로 서로 다른 계약을 비교할 수는 없습니다.

**첫 번째 · 출고 기준** `contract.json`

```text
ff4265759022d9fd4caad12aa12cd5d6511c7d80f0a190ca6b04a9bfcf0c3558
```

**두 번째 · 과거 기준** `contrast.json`

```text
6f68c2584755e836731b5a25a0838ca4705233939367733f1c06000d19b2e52b
```

| 확인한 값 | 출고 기준 | 과거 기준 |
| --- | ---: | ---: |
| 기준의 접수 경로(`channel`) NULL 건수 | 2 / 30 | 0 / 30 |
| 같은 후보의 NULL 건수 | 3 / 30 | 3 / 30 |
| NULL 비율 증가 | 약 3.33%p | 10%p |
| 판정 | PASS | BLOCK |

두 기준 모두 NULL 비율의 절대 상한은 20%입니다. 기준과 후보가 각각 30행 이상이면 상한 이내여도 **10%p 이상 증가**할 때 차단합니다. 두 기준은 차이를 설명하려고 만든 가상 통계입니다. 실제 검토에서는 출고 전에 정한 기준과 별도로 확인한 해시를 사용하세요. 후보에서 읽은 값으로 기대 해시를 자동 갱신하면 변경을 놓칠 수 있습니다.

## PowerShell에서 재현하기

저장소 루트에서 Python 3.11 이상으로 실행합니다. `$LASTEXITCODE`는 위에서부터 `0`, `1`, `1`입니다. 마지막 명령은 계약과 해시를 의도적으로 엇갈리게 전달합니다. `CONTRACT_PIN_MISMATCH`가 발생하며 해당 기준과의 비교는 완료되지 않습니다.

```powershell
$env:PYTHONPATH = "$PWD\src"
$demo = ".\examples\gate-demo"
$pin = "ff4265759022d9fd4caad12aa12cd5d6511c7d80f0a190ca6b04a9bfcf0c3558"
$pastPin = "6f68c2584755e836731b5a25a0838ca4705233939367733f1c06000d19b2e52b"

python -m insuredatagate check "$demo\manifest.json" --contract "$demo\contract.json" --contract-sha256 $pin --json
$LASTEXITCODE
python -m insuredatagate check "$demo\manifest.json" --contract "$demo\contrast.json" --contract-sha256 $pastPin --json
$LASTEXITCODE
python -m insuredatagate check "$demo\manifest.json" --contract "$demo\contract.json" --contract-sha256 $pastPin --json
$LASTEXITCODE
```

차단 위치와 조치를 오프라인 HTML에서 확인하려면 아래 명령을 이어서 실행합니다. 새 경로만 허용하므로 보고서가 이미 있으면 다른 파일명을 지정하세요. 차단 보고서 저장에 성공한 경우에도 검사 종료 코드는 `1`입니다.

```powershell
python -m insuredatagate check "$demo\manifest.json" --contract "$demo\contrast.json" --contract-sha256 $pastPin --html .\gate-review.html
```

모든 데이터와 작성자·검토자·출처 선언은 이 예제용으로 만든 허구입니다. PASS는 로컬 검사 통과를 뜻합니다. 권리 확인과 내용 검토는 사람이 담당합니다. 이 예제는 보험 인수·지급 판단에 사용하지 않습니다.
