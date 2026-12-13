# UI 참조와 적용

## v2 Windows와 오프라인 보고서

검토자는 검사를 준비하고, 출고 가능 여부와 차단 사유를 확인하고, 수정한 후보를 다시 검사한다. [Linear의 디자인 변경 기록](https://linear.app/now/behind-the-latest-design-refresh)에서 현재 작업의 위치와 사용할 수 있는 동작을 분명히 하는 원칙을 참고했다. 아래 화면은 합성 입력을 사용한 Windows WPF 컨트롤과 Chrome의 렌더링이다.

[계약을 입력한 실제 화면](images/workspace-contract.png)에서는 공개 실습 해시 64자가 한 줄에 들어간다. 입력 중의 ‘형식 확인됨’과 검사 후의 [PASS](images/workspace-pass.png)를 구분한다. 드롭 영역은 매니페스트만 안내하며 판정 필터와 상단 요약에서 ‘경고’로 용어를 통일했다.

[Stageshow 미리보기](../demo/stageshow/preview.html)는 같은 실습의 차단 사유를 설명하는 별도 애니메이션이다. 저장소를 내려받은 뒤 해당 HTML 파일을 열어 재생한다. [정지 화면](media/insuredatagate-stageshow.png)의 30개 칸은 건수만 나타낸다. 색을 칠한 세 칸의 위치는 실제 행 번호와 무관하다.

| 작업 | 확인한 문제 | 적용과 확인 |
|---|---|---|
| 검사 준비 | [기존 화면](images/workspace-before.png)에 대기 문구가 네 번 나오고 내보내기가 비활성 상태로 보였다. | [새 검사](images/workspace-start.png)에는 계약, 해시, 매니페스트 순으로 입력을 배치했다. 작은 창에서도 합성 전용 경고를 유지한다. 해시는 입력 형식과 실제 대조 결과를 구분한다. |
| 차단 원인 찾기 | 영문 코드만으로는 규칙을 고르기 어려웠고 설명 아래에 NULL 표본 수가 가려졌다. | [검사 결과](images/workspace-spike.png)에 한국어 규칙명, 공통 눈금의 비율, 분자와 분모를 함께 배치했다. 확대했을 때 전체 검사 범위가 잘리지 않게 줄을 바꾼다. |
| 개인정보 검토 | 위치 제한을 넘은 유형은 목록에서 찾을 수 없었다. | [유형별 집계](images/gate-types-detail.png)에서 탐지와 위치 생략 건수를 구분하고 기록된 위치만 펼친다. |
| 재검사 | 총건수가 같아도 다른 유형이 새로 나타날 수 있다. | [Windows](images/workspace-types.png)와 [HTML](images/gate-types-change.png)에 유형별 전후 수치를 표시한다. [320px 화면](images/gate-types-mobile.png)의 버튼과 유형명이 한 줄에 들어가는지 브라우저에서 검사한다. |
| 과거 결과 구분 | 이전 PASS 제목이 남으면 현재도 출고할 수 있다고 오해하기 쉽다. | 저장본은 ‘보관된 결과’, 내보내기 권한이 무효화된 결과는 ‘재검사 필요’로 표시하고 녹색 체크 표시를 지운다. |

WPF 캡처는 창 내부 영역을 보여 준다. 네이티브 파일 대화상자와 보조기기 사용 경험은 이 캡처로 검증할 수 없다. 화면의 PASS는 해당 시점의 로컬 검사 결과로 한정한다.

## 0.3 추가 요구와 실제 화면 대조

0.2 완료 뒤 새 사용자 요구로 검토 흐름을 다시 설계했다. 감독자의 VISUAL_REDESIGN_AUDIT / PENDING_INSURE_UI_FOLLOWUP을 먼저 읽었으며, 이 자료를 최신 실행 감사로 바꾸어 쓰지 않았다.

- **GitHub Files changed:** 공식 [검토 문서](https://docs.github.com/en/pull-requests/how-tos/review-pull-requests/reviewing-proposed-changes-in-a-pull-request)의 실제 [이미지](https://docs.github.com/assets/cb-109516/images/help/pull_requests/diff-settings-menu.png)를 정적 파일로 직접 열었다. 항목 탐색과 선택된 변경 단위를 본문에 연결하는 구조를 채택했다. 원문 diff, viewed/승인 상태, merge 버튼, 서비스 CSS·아이콘은 복제하지 않았다.
- **Linear inbox:** 공식 [2024-03-27 화면](https://linear.app/changelog/page/8)의 실제 [inbox PNG](https://webassets.linear.app/images/ornj730p/production/07674ddb4de363e709275146e817e5dc485a9a75-3312x1792.png)를 내려받아 열었다. 정렬된 행, 작은 문맥 영역, 선택 항목에 집중하는 계층을 대조했다. [2026-03-12 공식 설명](https://linear.app/now/behind-the-latest-design-refresh)도 확인했지만, 2024 화면을 최신 앱 실행 화면이라고 부르지 않는다. 이미지·사진·로고·아이콘·제품 CSS를 앱이나 저장소 자산으로 복제하지 않았다. Linear 자료를 오픈소스 라이선스로 오인하지 않는다.
- **Product Design:** index/audit/user-context와 design-audit-framework를 실제 읽고 preflight를 실행했다. 저장 context가 없었다. 사용자 과제, 정보 구조, 복구, 값 정렬, 접근성 한계를 분리해 기존 캡처와 새 캡처를 검토했다. source 이미지를 두고 제작한 faithful clone이 아니라 기존 제품 코드의 업무 흐름 개선이다.
- **UI/UX Pro Max:** `progressive disclosure filtering data table error recovery --domain ux -n 3`을 실행했다. 확인한 결과는 Feedback/Error Recovery, Responsive/Table Handling/Web, Accessibility/Error Messages다. 구체 복구와 좁은 화면의 행 재구성을 채택했고, 정적 결과 문서에 불필요한 aria-live/자동 alert는 채택하지 않았다.

적용 위치는 `comparison.review`, `reporting._review_workspace/_review_index/_recovery/_integrity`, `guidance.recovery`와 CLI `review`다. 무변화 여섯 타일을 접힌 inventory로, 같은 case의 input/gold 필드를 하나의 직접 검토 단위로, source 영향은 양쪽 split을 나란히 읽는 행으로 바꾸었다. source-only 항목은 큰 반복 상자 대신 간결한 연결 행이다. native fragment 필터와 entity anchor는 하나의 URL 상태를 쓰므로 이전 대상이 다른 필터를 침범하지 않는다.

추가 이미지의 원본·SHA 기록, 실제 UIPro 결과와 preflight는 로컬 `reports/runs/20261031T175659Z-v030-design-9e4509`에 보존한다. 공식 이미지의 첫 web fetch는 내부 오류, auto=format URL은 AVIF였으므로 같은 공식 원본 PNG를 확인했다. 접근 차단이나 보안정책을 우회하지 않았다. 새 앱·로그인 탭·사용자 브라우저는 조작하지 않았다. 독립 headless 검증은 사용자에게 화면 제어를 배정받은 뒤 수행했다.

새 화면의 실제 검증과 한계는 [REVIEW_WORKSPACE.md](REVIEW_WORKSPACE.md), [VALIDATION.md](../VALIDATION.md)에 기록한다. 출처 패턴의 채택과 내부 시각 검토를 사용자 선호·시장 경쟁력·외부 전문가 인증으로 바꾸어 말하지 않는다.

---

2026-11-01 KST. 합성 보험 평가 데이터를 배포하기 전 검증·변경·차단 사유를 읽는 **정적 결과 문서**가 대상이다. 감독자의 비중복 조사 메모로 후보를 선정하고, 소유 작업자가 UI/UX Pro Max를 실제 읽어 UX 검색을 실행한 뒤 아래 1차 문서·공개 소스·라이선스를 재확인했다. 초기 구현이 이 자료에서 출발했다고 소급 주장하지 않는다.

| 확인한 참조 | 채택한 정보 구조와 실제 적용 | 제외한 요소와 이유 | 출처·권리 범위 |
| --- | --- | --- | --- |
| [GX Data Docs 0.18.21](https://docs.greatexpectations.io/docs/0.18/reference/learn/terms/data_docs/) | 기계 검증 결과를 브라우저에서 읽는 문서로 제공하고 요약에서 상세 근거로 이동한다. `reporting.render_html`, `_summary`, `_issues`, `_files`; 새 header issue-count/사유 anchor | GX 의존성·데이터 연결·원격 사이트·생성 템플릿·JS는 추가하지 않았다. 이번 도구는 로컬 합성 자료에 필요한 작은 계약만 실행한다 | 프로젝트 [LICENSE](https://github.com/fivetran/great_expectations/blob/develop/LICENSE)는 Apache-2.0으로 확인. 웹 문서는 버전 고정된 과거 설명이며 현재 API/서비스를 보증하지 않는다. 문서·UI 자산 권리는 별도이며 복사하지 않았다 |
| [DVC diff command source](https://github.com/treeverse/dvc/blob/main/dvc/commands/diff.py) | 상태별 변경과 hash·요약의 분리. 기존 `comparison._projection/_changes/compare`의 의미적 비교를 유지하고 `reporting._changes`와 header의 added/removed/modified entry 수를 연결 | DVC 런타임·캐시·클라우드 remote와 renamed 추정은 추가하지 않았다. 우리의 ID 변경은 추가/삭제이며 파일 위치 이동은 의미 변경과 다르다. 이전/새 정답 값을 보여주지 않는다 | [LICENSE](https://github.com/treeverse/dvc/blob/main/LICENSE) Apache-2.0. 공개 command 소스에서 상태·요약 패턴을 확인했으며 코드를 가져오지 않았다. 감독 조사에서 diff 문서의 429가 보고되어 소유 작업자는 접근 가능한 공개 소스를 확인했다 |
| [GitHub Actions run logs](https://docs.github.com/en/actions/how-tos/monitor-workflows/use-workflow-run-logs) | 결론→문제 위치→실패 근거의 계층. header gate status/issue-count → `#issues` → `_issues`의 code/location/reason; hash 표는 별도 근거 | GitHub의 CSS·아이콘·상표·서비스 화면과 rerun 버튼을 복제하지 않았다. 정적 문서의 gate PASS를 실제 CI 성공이나 사람의 승인으로 합치지 않는다 | GitHub Docs [LICENSE](https://github.com/github/docs/blob/main/LICENSE)는 CC-BY-4.0, [LICENSE-CODE](https://github.com/github/docs/blob/main/LICENSE-CODE)는 MIT로 확인. 문서 라이선스를 GitHub 서비스 UI·로고 복제 허가로 해석하지 않는다 |

## UI/UX Pro Max의 실제 검색과 적용

실행: `python -B <skill>/scripts/search.py "error summary validation" --domain ux -n 3`, exit 0. 원본 기록은 `reports/runs/20261031T163932Z-ui-pro/search.txt`다. Source는 ux-guidelines.csv, 상위 결과는 **Forms / Accessibility / Focusable Error Summary / Web**로 확인했다.

현재 화면에는 입력 폼이나 submit이 없으므로 상단의 요약·대상 연결·키보드 접근 원칙만 적용했다. 이슈가 있으면 정확한 개수와 `#issues` native anchor, 44px 이상의 링크 높이, 가시 초점을 제공하고 Enter로 해당 제목에 이동한다. 이슈 0건에는 작동하지 않는 링크를 만들지 않는다. 완전한 비교에는 변경 entry 수를 보이고 partial에는 수치를 만들지 않는다.

동적 `role=alert`·aria-live·JS 자동 초점, 앱 전용 safe area/haptics/Phosphor·웹폰트·아이콘 라이브러리를 추가하지 않았다. 실제 stack은 plain HTML/CSS이므로 Tailwind/React 스택 검색을 했다고 표시하지 않는다. 고정된 업무 문서 계층과 기존 ink/paper/teal 토큰을 유지한다. 단순히 “AI 느낌이 없다”는 점수나 사용자 선호 개선율을 만들지 않는다.

## 검증과 경계

HTML 단위 회귀, 실제 Chrome의 PASS/BLOCK/동일/변경/partial/악성 metadata/버전 재사용 경로, 좁고 넓은 화면·375px·가로 화면, Tab/Enter·이슈 이동·대비·넘침·본문 비노출을 실제로 검증했다. Chrome 24건과 원격 Chromium 24건이 통과했으며 실제 결과와 CI는 [VALIDATION.md](../VALIDATION.md), 계획은 [release-review plan](superpowers/plans/2026-11-01-release-review.md)에 기록한다. 명시된 원문·정답 경계와 외부 리소스 없는 CSP를 유지한다.

외부 코드·CSS·로고·아이콘·폰트·스크린샷·템플릿을 복사하지 않았다. 저장소의 화면은 우리 합성 예제를 실제 렌더링한 것이다. 출처는 설계 검토 근거이며 독립 전문가 검수나 인기 순위·규제 준수 인증이 아니다. 보안정책상 거절된 경로를 우회하거나 브라우저 잠금을 해제하지 않았다.
