"""Single-file, script-free v2 release review. Only render projected evidence."""

from html import escape

from .report_v2 import review_order, severity_for
from .review_v2 import GUIDANCE, project

_LABELS = {
    "integrity": "데이터 무결성",
    "pii": "개인정보 보호",
    "contract": "데이터 계약",
}
_SEVERITIES = {"FAIL": "차단", "WARN": "주의", "INFO": "정보"}
_KIND_LABELS = {
    "KR_RRN": "주민등록번호",
    "KR_ACCOUNT": "계좌번호",
    "PAN": "카드번호",
    "KR_MOBILE": "휴대전화번호",
    "EMAIL": "이메일",
}
_ICONS = {
    "PASS": '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
    "FAIL": '<path d="M8 3h8l5 5v8l-5 5H8l-5-5V8zM12 8v5m0 3v.1"/>',
    "NOT_RUN": '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>',
    "up": '<path d="M5 10 12 3l7 7m-7-7v17"/>',
    "logo": '<path d="M20 8V3H3v16h5M3 8h11M8 3v10M3 13h5"/><circle cx="15" cy="15" r="5"/><path d="m19 19 3 3"/>',
}
_STYLE = """
*{box-sizing:border-box}
:root{--ink:#142441;--sub:#526480;--muted:#f5f7fc;--rule:#dce4f0;--blue:#284fc9;--teal:#007260;
--red:#b32643;--amber:#874c09;--round:15px;--shadow:0 3px 8px #10255005}
::selection{background:#ccdcff;color:#112653}
body{margin:0;color:var(--ink);background:#f2f5fb;font:16px/1.58 "Segoe UI","Malgun Gothic",sans-serif;
font-variant-numeric:tabular-nums;word-break:keep-all;overflow-wrap:anywhere}
main,.brand,footer{width:min(1160px,93%);margin:auto}
h1,h2,p,ul{margin:0}ul{list-style:none;padding:0}
h1,h2{line-height:1.35;letter-spacing:-.04em;text-wrap:balance}
svg{width:1.25em;height:1.25em;flex:none;vertical-align:middle}
a,summary{color:var(--blue);text-underline-offset:4px;cursor:pointer}
a:focus-visible,summary:focus-visible,article:focus-visible{outline:3px solid #1845b6;outline-offset:3px}
code,.num{font-family:Consolas,"Liberation Mono",monospace;word-break:break-word}
.brand,.identity,.verdict,.gate,.article-head,.balance,.rank,.back,.metric,.row,.rule-name{display:flex;align-items:center;gap:12px}
.brand,.balance,.article-head,.row{justify-content:space-between}
.brand{padding:16px 0;color:var(--sub);font-size:.88rem}
.identity{font-weight:700;letter-spacing:-.03em;color:var(--ink);font-size:1.23rem;gap:10px}
.identity svg{color:white;background:var(--blue);width:35px;height:35px;padding:6px;border-radius:9px}
.mast{background:white;border-bottom:1px solid var(--rule)}
.sheet{padding-top:26px}
header,nav,article,.clean,.entries,.observations,.note{border:1px solid var(--rule);border-radius:var(--round);
background:white;box-shadow:var(--shadow)}
header{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);align-items:center;gap:5%;padding:29px 36px}
header>ul,.matrix{font-size:.94rem}
header>ul{display:grid;gap:6px}
.verdict{flex-wrap:wrap;margin-bottom:10px}
h1{font-size:clamp(1.85rem,3vw,2.25rem);font-weight:700}
strong,.rank b,.article-head b,.gate b{font-size:.8rem;font-weight:700;letter-spacing:.01em;padding:3px 9px;
background:#dff7f1;color:#006554;border-radius:6px}
.block strong,.gate.FAIL b,.rank b.FAIL,.article-head b.FAIL{color:#ac1e3a;background:#ffeaef}
.why{color:var(--sub);max-width:36em;text-wrap:pretty}
.first{display:inline-flex;align-items:center;min-height:44px;padding:9px 17px;margin-top:18px;
font-size:.92rem;text-decoration:none;color:white;font-weight:600;background:var(--blue);border-radius:8px}
.first:hover{background:#173eaf}
.gate{padding:10px 15px;border-radius:9px;background:var(--muted)}
.gate span{margin-left:auto;font-size:.83rem;color:var(--sub)}
.gate b{min-width:5.6em;text-align:center}
.PASS,.INFO,.PASS svg{color:var(--teal)}
.FAIL{color:var(--red)}
.NOT_RUN,.WARN{color:var(--amber)}
.gate.NOT_RUN b,.rank b.WARN,.article-head b.WARN{background:#fff1d6;color:#784408}
.gate div{color:var(--ink);font-weight:600}
.balance{margin:20px 2px 14px;flex-wrap:wrap;gap:6px;font-size:.95rem;text-wrap:balance}
.balance p{color:var(--sub);font-size:.875rem}
.workspace{display:grid;grid-template-columns:28% minmax(0,1fr);gap:18px;align-items:start}
nav{padding:18px 10px 10px}
nav h2{font-size:.96rem;padding:0 11px 15px}
nav li+li{border-top:1px solid var(--rule)}
nav a{display:block;padding:14px 12px;text-decoration:none;color:var(--ink);border-radius:9px}
nav a:hover,summary:hover,.back:hover{background:#edf3ff}
nav:focus-visible{outline:2px solid var(--blue);outline-offset:-2px}
nav a:focus-visible{outline-offset:-3px}
.rank{justify-content:space-between;font-size:.86rem;margin-bottom:6px;gap:8px}
.rank span{font-weight:600;color:var(--sub)}
.rule-name{line-height:1.5;font-weight:600}
article{padding:26px 30px;scroll-margin-top:18px}
article+article{margin-top:16px}
article:target{outline:2px solid var(--blue);outline-offset:-2px}
.article-head{gap:8px;flex-wrap:wrap;margin-bottom:14px}
.article-head h2{font-size:1.32rem;margin-right:auto}
.article-head code{font-size:.82rem;color:var(--sub)}
.action{padding:14px 16px;font-size:.96rem;color:#30486e;background:#f0f5ff;border-radius:9px}
.action b{color:#2046a8;margin-right:.6em}
.locations{margin-top:20px}
.kinds,.composition{width:100%;border-collapse:collapse;font-size:.92rem;margin-bottom:6px}
.kinds caption{text-align:left;font-weight:600;margin-bottom:10px}
.kinds th,.kinds td,.composition th,.composition td{padding:10px 12px;text-align:right;border-bottom:1px solid var(--rule)}
.kinds th:first-child,.composition th:first-child{text-align:left}
.kinds thead,.composition thead{background:var(--muted);color:var(--sub);font-size:.86rem}
.kinds tbody td:first-of-type,.composition tbody td:last-child{font-weight:700}
.kinds~details{border-bottom:1px solid var(--rule)}
.partial{color:var(--amber);margin-bottom:8px;font-size:.92rem}
.row{flex-wrap:wrap;gap:5px;padding:12px 14px;background:var(--muted);font-size:.9rem;border-bottom:1px solid var(--rule)}
.row:first-child{border-radius:8px 8px 0 0}
.row:last-child{border-radius:0 0 8px 8px;border:0}
.row:only-child{border-radius:8px}
.row span{color:var(--sub)}
.row code{font-weight:600}
small,.back,.numbers{font-size:.86rem;color:var(--sub)}
.back{font-weight:600;color:var(--blue);gap:4px;text-decoration:none;padding:10px 6px;border-radius:6px}
.back svg{width:1em}
.numbers{margin-top:8px;display:flex;justify-content:space-between;align-items:center;gap:8px}
summary{padding:12px 8px;font-weight:600}
.profile{width:100%;display:grid;gap:6px;margin:8px 0}
.metric{gap:10px;display:grid;grid-template-columns:2.5em 1fr minmax(6em,auto) 5em}
.metric .num{text-align:right}
meter{width:100%;height:18px;accent-color:var(--blue)}
meter::-webkit-meter-bar{background:#dce4f1;border:0}
meter::-webkit-meter-optimum-value{background:var(--blue)}
.delta{justify-self:end;font-size:.92rem;color:var(--red);padding-top:4px}
.clean,.observations{margin-top:18px;padding:30px 36px}.clean h2{margin-bottom:8px;font-size:1.28rem}
footer{padding:20px 0 36px;color:var(--sub);font-size:.86rem}
@media(max-width:850px){
header{grid-template-columns:1fr;gap:22px;padding:24px}
.balance{gap:6px}
.workspace{grid-template-columns:100%;gap:12px}
nav{padding:16px 8px 6px}
nav h2{padding:0 14px 10px}
nav a{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px;padding:12px 14px}
.rank{margin:0;order:2}
article,.clean{padding:22px}
}
@media(max-width:540px){
body{font-size:15px;--round:12px}
main,.brand,footer{width:calc(100% - 24px)}
.sheet{padding-top:14px}
.brand{font-size:.77rem;gap:5px;flex-wrap:wrap;padding:12px 0}
.identity{font-size:1rem;gap:6px}.identity svg{width:29px;height:29px;padding:5px}
header,article,.clean{padding:18px 14px}
.gate{gap:5px;font-size:.85rem;padding:9px 7px}.gate span,.gate b{font-size:.76rem}
.gate b{padding:3px 5px;min-width:4.9em}
.balance{margin-top:14px}.balance p{font-size:.82rem}
.rank,.rank b,.rule-name{font-size:.84rem;gap:5px}
.metric{gap:5px;font-size:.82rem;grid-template-columns:2.2em 1fr auto 4em}
.numbers{flex-wrap:wrap}.article-head code,.row{font-size:.81rem}
.kinds,.kinds thead,.composition,.composition thead{font-size:.81rem}
.kinds th,.kinds td,.composition th,.composition td{padding:9px 4px}
.row,.action{padding:10px}
}
@media print{
body,.mast,.sheet,nav{background:white;color:black}
.identity,.brand,.identity svg,strong,.block strong{background:white;color:black}
main,footer,.brand{width:100%}
.workspace{display:block}nav,.back,.first{display:none}
article,.row,header{break-inside:avoid;box-shadow:none}
article:target{outline:none}details::details-content{content-visibility:visible}
}
"""


def _icon(name):
    return (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" '
        'stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">'
        + _ICONS[name]
        + "</svg>"
    )


def _profile(metrics):
    if not metrics:
        return ""
    parts = []
    for name, (nulls, rows) in zip(("기준", "후보"), metrics):
        ratio = nulls / rows
        parts.append(
            f'<div class="metric"><span>{name}</span>'
            f'<meter aria-label="{name} NULL 비율" max="{rows}" value="{nulls}"></meter>'
            f'<span class="num">{nulls} / {rows}</span><b class="num">{ratio:.2%}</b></div>'
        )
    (a, b), (c, d) = metrics
    delta = 100 * (c * b - a * d) / (b * d)
    return f'<div class="profile">{"".join(parts)}<b class="delta">NULL 비율 변화 {delta:+.2f}%p</b></div>'


def _location(item, valid):
    mask = f"<code>{escape(item.mask)}</code>" if item.mask else ""
    metrics = _profile(item.metrics) if valid else ""
    return (
        f'<li class="row"><code>{escape(item.location)}</code>{mask}'
        f"<span>{_LABELS[item.gate]}</span>{metrics}</li>"
    )


def _kind_locations(kinds, entries, complete):
    summary, groups = [], []
    for kind in sorted(kinds, key=lambda key: (-kinds[key], key)):
        label, count = _KIND_LABELS[kind], kinds[kind]
        locations = [_location(item, True) for item in entries if item.kind == kind]
        shown = len(locations)
        summary.append(
            f'<tr><th scope="row">{label}</th><td>{count:,}</td>'
            f"<td>{shown:,}</td><td>{count - shown:,}</td></tr>"
        )
        if shown:
            groups.append(
                f'<details data-kind="{kind}"><summary>{label} 위치 {shown:,}건</summary>'
                f"<ul>{''.join(locations)}</ul></details>"
            )
    note = (
        ""
        if complete
        else '<p class="partial">개인정보 검사가 미완료되어 검사한 범위의 건수만 표시합니다.</p>'
    )
    return (
        f'{note}<table class="kinds"><caption>유형별 발생 건수와 위치 수</caption>'
        '<thead><tr><th scope="col">유형</th><th scope="col">발생</th>'
        '<th scope="col">위치 표시</th><th scope="col">위치 생략</th></tr></thead>'
        f"<tbody>{''.join(summary)}</tbody></table>{''.join(groups)}"
    )


def _locations(items, valid):
    entries = [_location(item, valid) for item in items]
    rows = "<p>표시할 위치가 없습니다. 전체 검사를 다시 실행하세요.</p>"
    if entries:
        rows = f"<ul>{''.join(entries[:3])}</ul>"
    if len(entries) > 3:
        rows += (
            f"<details><summary>나머지 위치 {len(entries) - 3:,}건 보기</summary>"
            f"<ul>{''.join(entries[3:])}</ul></details>"
        )
    return rows


def _article(code, count, details, valid, kinds, pii_complete):
    title, action = GUIDANCE[code]
    entries = [item for item in details if item.code == code]
    if kinds:
        rows = _kind_locations(kinds, entries, pii_complete)
    else:
        rows = _locations(entries, valid)
    scope = "확인" if kinds and not pii_complete else "전체"
    shown = (
        f"{scope} {count:,}건 중 위치 {len(entries):,}건 표시"
        if valid
        else f"참고 위치 {len(entries):,}건"
    )
    return (
        f'<article id="rule-{code}" tabindex="-1" aria-labelledby="title-{code}"><div class="article-head">'
        f'<b class="{severity_for(code)}">{_SEVERITIES[severity_for(code)]}</b><h2 id="title-{code}">{title}</h2>'
        f'<code>{code}</code></div><p class="action"><b>조치</b>{action}</p>'
        f'<div class="locations">{rows}</div><div class="numbers">'
        f"<span>{shown}</span>"
        f'<a class="back" href="#rules">{_icon("up")}규칙 목록</a></div></article>'
    )


def _workspace(counts, details, valid, pii_counts, pii_complete):
    if not counts:
        if not valid:
            return '<section class="clean"><h2>결과를 확인할 수 없습니다</h2><p>원본 매니페스트로 다시 검사하세요.</p></section>'
        return (
            '<section class="clean"><h2>사람이 확인할 항목</h2>'
            "<p>출처 사용 권리와 정답의 정확성은 별도로 확인하세요. "
            "모델 입력을 저장할 때는 로컬 파일을 다시 검사합니다.</p></section>"
        )
    links, articles = [], []
    for code in sorted(counts, key=review_order):
        severity = severity_for(code)
        links.append(
            f'<li><a href="#rule-{code}"><span class="rank">'
            f'<b class="{severity}">{_SEVERITIES[severity]}</b><span>{counts[code]:,}건</span></span>'
            f'<span class="rule-name">{GUIDANCE[code][0]}</span></a></li>'
        )
        articles.append(
            _article(
                code, counts[code], details, valid, pii_counts.get(code), pii_complete
            )
        )
    return (
        '<div class="workspace"><nav id="rules" tabindex="-1" aria-label="규칙 목록">'
        f"<h2>규칙별 검토</h2><ul>{''.join(links)}</ul></nav><div>{''.join(articles)}</div></div>"
    )


def render_gate(report):
    valid, checks, counts, details = project(report)
    pii_counts = report.get("pii_counts", {}) if valid else {}
    pii_complete = checks["pii"][1]
    passed = valid and report["status"] == "PASS"
    status = "PASS" if passed else "BLOCK"
    if not valid:
        title = "보고서 검증 실패"
        why = "판정과 근거를 검증할 수 없습니다. 아래 위치는 참고용이며 전체 검사를 다시 실행해야 합니다."
    elif passed:
        title = "로컬 검사 통과"
        why = "세 검사를 모두 통과했습니다. " + (
            "아래 주의·정보 항목도 확인하세요." if counts else "기록된 위반이 없습니다."
        )
    else:
        title = "출고 보류"
        why = "내보내기가 차단됐습니다. 원인을 수정한 뒤 다시 검사하세요."
    first = ""
    if valid and counts:
        code = min(counts, key=review_order)
        first = f'<a class="first" href="#rule-{code}">{GUIDANCE[code][0]} 확인</a>'
    gates = []
    for gate, (state, complete) in checks.items():
        coverage = "검사 완료" if complete else "검사 미완료"
        gates.append(
            f'<li class="gate {state}">{_icon(state)}<div>{_LABELS[gate]}</div>'
            f"<span>{coverage}</span><b>{state}</b></li>"
        )
    total = sum(counts.values())
    scope = "확인" if pii_counts and not pii_complete else "전체"
    if not valid:
        balance = "집계 확인 불가"
    elif total > len(details):
        balance = f"{scope} {total:,}건 · 위치 {len(details):,}건 표시 · 위치 {total - len(details):,}건 생략"
    elif total:
        balance = f"규칙 {len(counts)}개 · {scope} {total:,}건 표시"
    else:
        balance = "검사 항목 이상 없음"
    hint = "행과 열은 1부터 셉니다. 민감한 원문은 숨겼습니다." if counts else ""
    note = (
        "출처 사용 권리와 정답 정확성은 사람이 별도로 확인해야 합니다."
        if counts
        else ""
    )
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{status} · 데이터 출고 검토 | InsureDataGate</title><style>{_STYLE}</style></head>
<body><div class="mast"><div class="brand"><span class="identity">{_icon("logo")}InsureDataGate</span>
<span>출고 검토 보고서 · v2</span></div></div>
<main><div class="sheet"><header class="{status.lower()}"><div>
<div class="verdict"><h1>{title}</h1><strong>{status}</strong></div><p class="why">{why}</p>{first}</div>
<ul aria-label="검사 범위">{"".join(gates)}</ul></header>
<div class="balance"><b>{balance}</b><p>{hint}</p></div>
{_workspace(counts, details, valid, pii_counts, pii_complete)}</div></main>
<footer>합성 데이터 전용 · 오프라인 검사 기록입니다. {note}</footer>
</body></html>"""
