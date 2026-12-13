# InsureDataGate 출고 검사 데모

[MP4](../../docs/media/insuredatagate-stageshow.mp4) · [GIF](../../docs/media/insuredatagate-stageshow.gif) · [정지 화면](../../docs/media/insuredatagate-stageshow.png) · [모바일 요약](../../docs/media/insuredatagate-compact.png)

저장소를 내려받고 [preview.html](preview.html)을 브라우저에서 열면 설치나 서버 없이 재생할 수 있다. 재생 버튼을 눌러 시작한다. 화면 아래에 같은 내용을 글로 제공한다.

## 영상이 보여 주는 검사

[합성 실습](../../examples/gate-demo/README.md)의 두 번째 계약인 `contrast.json`을 사용했다. 데이터셋이나 저장 보고서를 읽지 않는 [React 장면](GateDemo.tsx)으로, 결과와 설명은 공개된 예제 수치로 구성한다. 실제 검사와 대조할 때는 [Windows 앱의 BLOCK 화면](../../docs/images/workspace-spike.png)과 [실습 회귀 테스트](../../tests/test_gate_demo.py)를 사용한다.

| 재생 위치 | 화면에서 확인할 내용                                                                                      |
| --------- | --------------------------------------------------------------------------------------------------------- |
| 0–3초     | 이미 입력한 기준 계약과 해시 형식을 확인한 뒤 매니페스트를 연다.                                          |
| 3–6초     | 검사 후 무결성과 개인정보는 PASS, 데이터 계약은 FAIL로 표시된다.                                          |
| 6–9초     | 선택 열 `document_count`는 NULL을 허용한다. 이 변경은 정보로 표시된다.                                    |
| 9–12초    | 접수 경로의 NULL 비율이 0/30에서 3/30으로 10%p 증가했다. 이 규칙으로 출고가 보류되고 내보내기가 차단된다. |

시작 화면의 그림은 앱과 같은 리소스를 사용한다. 파일 선택창과 입력 절차를 간추렸으며 결과의 30칸은 건수만 표시한다. 색칠된 칸은 행 번호를 뜻하지 않는다. 모션 감소 설정에서는 마지막 검사 결과가 바로 보인다. GIF는 한 번 재생하며, README의 좁은 화면에는 세로로 다시 배치한 정지 화면을 제공한다.

## 영상 다시 만들기

[Stageshow](https://benji.org/stageshow)의 [고정 소스](https://github.com/benjitaylor/skills/tree/299140fafd08df55a9c234e610c3f64af3f45531/stageshow)를 사용한다. `loading` 예제의 고정된 목록과 순차적인 상태 전환을 참고했고, 탐색 대상과 표시 내용은 InsureDataGate의 검사 흐름에 맞췄다. 키트는 외부에 둔다. [라이선스](https://github.com/benjitaylor/skills/blob/299140fafd08df55a9c234e610c3f64af3f45531/stageshow/LICENSE)는 해당 소스에 포함된다.

제작 환경은 Node.js 26, Vite 7.1.7, React와 React DOM 19.1.1, lucide-react 0.468.0, Playwright Core 1.65.1, Chrome, FFmpeg와 FFprobe다. 모두 데모 제작에만 사용한다. Python 검사기와 Windows 앱에는 추가 의존성이 없다.

기존 도구의 위치에 맞춰 아래 환경 변수를 지정하고 저장소 루트에서 실행한다. 각 출력 폴더는 새 경로를 지정한다. 렌더러는 결과를 자동으로 저장소에 덮어쓰지 않는다.

```powershell
$env:STAGESHOW_ROOT = "C:\tools\skills\stageshow"
$env:DEMO_NODE_MODULES = "C:\tools\demo\node_modules"
$env:PLAYWRIGHT_CORE_PATH = "$env:DEMO_NODE_MODULES\playwright-core"
$env:CHROME_PATH = "$env:ProgramFiles\Google\Chrome\Application\chrome.exe"
$run = Join-Path $env:TEMP ("insuredatagate-" + [guid]::NewGuid())
node demo/stageshow/render.mjs "$run-proof" --proof
node demo/stageshow/render.mjs "$run-video"
```

- `--proof`는 정지 포스터와 모바일 화면, 장면별 PNG를 만든다. 커서가 누르는 대상과 ‘선택 열 추가’에서 ‘NULL 비율 급증’으로 돌아오는 흐름을 확인한다.
- 옵션 없이 실행하면 30fps 고정 시계로 360프레임을 그려 H.264 MP4와 800×450 GIF를 만든다. 출력 폴더의 `compact.png`는 저장소에서 `insuredatagate-compact.png`로 사용한다.
- `--serve`는 빌드한 장면만 루프백 주소로 제공한다. 출력된 주소에서 너비를 바꿔 보거나 Stageshow의 `scripts/film.mjs`로 장면을 검토할 수 있다. 종료는 Ctrl+C다.
- 갱신 후 `python -m unittest tests.test_stageshow tests.test_gate_demo -v`로 링크, 미디어 헤더, 계약 해시와 실제 판정을 확인한다. 전체 검증은 [검증 기록](../../VALIDATION.md)에 정리한다.

## 확인한 결과와 한계

고정 시계로 매니페스트 선택, 검사, 차단, 선택 열 확인, 차단 사유 복귀를 순서대로 확인했다. 첫 렌더링에서는 한글 규칙명이 줄 높이보다 컸다. 행 높이를 조정하고 두 화면 폭에서 글자 잘림 검사를 추가했다. 검사 중에는 기존 입력 화면에 진행 상태를 표시한다.

| 확인 항목 | 결과 |
|---|---|
| 미디어 | FFprobe로 1280×720 MP4의 360프레임과 800×450 GIF의 120프레임을 읽었다. 두 파일 모두 12초다. |
| 오프라인 재생 | Chrome에서 로컬 파일로 열고 390px와 1280px에서 자동 재생 없이 시작, 재생·일시 정지·10.5초 이동, 가로 스크롤과 외부 요청 없음을 확인했다. |
| 공식 Stageshow 리허설 | 390px 정지 화면은 통과했다. 1280px 정지 화면은 두 패널을 개별 기준으로 측정해 여백 경고가 남았다. 실제 바깥쪽 좌우와 아래 여백은 42px다. 좌측에는 검사 목록, 우측에는 선택한 규칙의 근거를 유지했다. |
| 모션 | 두 폭에서 실시간 리허설의 표본 간격이 기준을 넘었다. 1280px에서는 판정 아이콘의 반 픽셀 정렬 경고도 있었다. 고정 시계로 인코딩한 프레임 검사와 실시간 모션 검사를 구분한다. 실시간 리허설 통과는 확인하지 못했다. |
