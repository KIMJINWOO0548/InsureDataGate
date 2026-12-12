using System.Text.Json.Serialization;

namespace InsureDataGate.Desktop;

// The v1 reader accepts only the original issue fields. V2 review rows are derived
// from validated findings and counts and never become part of a saved report.
internal sealed record ReviewItem(string Code, string Location, string Message, string? Severity = null)
{
    [JsonIgnore] public string Gate { get; init; } = "";
    [JsonIgnore] public string? PiiKind { get; init; }
    [JsonIgnore] public int Occurrences { get; init; } = 1;
    [JsonIgnore] public int RuleTotal { get; init; } = 1;
    [JsonIgnore] public int RuleDetails { get; init; } = 1;
    public bool RequiresReview => Code is "SOURCE_APPROVAL" or "GOLD_APPROVAL" or "SELF_REVIEW";
    public string Kind => Severity switch
    {
        "INFO" => "정보",
        "WARN" => "경고",
        _ => RequiresReview ? "선언 확인" : Code == "CHECK_NOT_RUN" ? "미실행" : "실패",
    };
    public string GateLabel => Gate switch
    {
        "PII" => "개인정보",
        "INTEGRITY" => "무결성",
        "CONTRACT" => "데이터 계약",
        _ => "미완료 검사"
    };
    public string Title => PiiKind switch
    {
        "KR_MOBILE" => "휴대전화번호",
        "KR_RRN" => "주민등록번호",
        "KR_ACCOUNT" => "계좌번호",
        "EMAIL" => "이메일",
        "PAN" => "카드번호",
        _ => GateLabel
    };

    public bool Matches(string query, string gate, string severity)
    {
        if (gate.Length > 0 && gate != Gate || severity.Length > 0 && severity != Severity) return false;
        return query.Length == 0 || Contains(Code) || Contains(Location) || Contains(Kind) ||
            Contains(Gate) || Contains(GateLabel) || Contains(Title) || Contains(PiiKind) || Contains(Severity);

        bool Contains(string? text) => text?.Contains(query, StringComparison.OrdinalIgnoreCase) == true;
    }

    public static ReviewItem[] FromReport(InspectionReportV2 report)
    {
        var rows = new List<ReviewItem>();
        var details = report.Events.ToLookup(item => item.Code);
        foreach (var (code, count) in report.Counts)
        {
            int retained = details[code].Count();
            foreach (var item in details[code])
            {
                string evidence = item.Metrics is { } metrics ?
                    $"기준 NULL  {metrics.BaselineNulls:N0} / {metrics.BaselineRows:N0}\n" +
                    $"후보 NULL  {metrics.CandidateNulls:N0} / {metrics.CandidateRows:N0}" :
                    item.Kind is null ? "" : item.Summary;
                rows.Add(new ReviewItem(code, item.Location, evidence, item.Severity)
                {
                    Gate = item.Gate, PiiKind = item.Kind, RuleTotal = count, RuleDetails = retained
                });
            }
            if (count > retained)
            {
                // CHECK_NOT_RUN spans gates. The omitted part has no reliable gate or PII kind.
                rows.Add(new ReviewItem(code, $"위치 생략 · {count - retained:N0}건",
                    "상세 위치는 보고서당 200건까지 기록됩니다. 표시된 원인을 먼저 수정한 뒤 다시 검사하세요.",
                    InspectionReportV2.Severity(code))
                {
                    Gate = InspectionReportV2.GateOf(code), Occurrences = count - retained,
                    RuleTotal = count, RuleDetails = retained
                });
            }
        }
        return rows.OrderBy(row => row.Severity switch
        {
            "FAIL" => row.Code == "CHECK_NOT_RUN" ? 1 : 0,
            "WARN" => 2,
            _ => 3
        }).ToArray();
    }

    public string Evidence() =>
        $"{Title}  ·  {Kind}\n{Code}\n\n{Guidance()}\n\n" +
        (Location == "gold" ? "정답 파일 전체 · 행 정보 없음\n" : $"입력 위치  {Location}\n") +
        (Message.Length > 0 ? $"{Message}\n" : "") +
        $"\n같은 규칙  {RuleTotal:N0}건  ·  위치 {RuleDetails:N0}건  ·  생략 {RuleTotal - RuleDetails:N0}건";

    private string Guidance() => Code switch
    {
        "PII_UNMASKED" => "마스킹되지 않은 개인정보 패턴을 발견했습니다. 합성 입력에서 해당 값을 제거하거나 승인한 마스크로 전체를 대체하세요.",
        "PII_MASK_INVALID" => "마스킹 형식이 계약과 다릅니다. 해당 열의 마스크 규칙과 남아 있는 원문을 확인하세요.",
        "PII_SUSPECTED" => "개인정보일 수 있는 패턴입니다. 합성 식별자와 혼동할 수 있으므로 원본을 로컬에서 확인하세요. 이 경고만으로는 차단되지 않습니다.",
        "CHECK_NOT_RUN" => "필수 검사를 끝내지 못했습니다. 읽기 오류와 형식, 계약 설정을 확인한 뒤 전체 검사를 다시 실행하세요.",
        "CONTRACT_REQUIRED" => "검토한 기준 계약 파일을 선택하고 별도로 확인한 기대 SHA-256을 입력하세요.",
        "CONTRACT_PIN_INVALID" => "검토한 계약의 기대 SHA-256을 소문자 16진수 64자리로 입력하세요.",
        "CONTRACT_PIN_MISMATCH" => "계약 파일과 기대 SHA-256이 다릅니다. 검토한 기준 파일과 독립적으로 확인한 해시를 대조하세요.",
        "CONTRACT_READ" => "기준 계약을 읽지 못했습니다. 로컬 드라이브의 일반 파일인지, 읽을 수 있는지 확인하세요.",
        "CONTRACT_ROLE_CONFLICT" => "기준 계약과 후보 데이터는 각각 독립된 파일을 사용하세요.",
        "CONTRACT_DATASET_MISMATCH" => "기준 계약의 데이터셋이 다릅니다. 같은 데이터셋의 검토된 기준을 선택하세요.",
        "CONTRACT_INVALID" => "계약 버전과 필수 선언, 열별 집계 및 NULL 상한을 확인하세요.",
        "CONTRACT_COLUMNS_INVALID" => "후보 매니페스트의 열 이름, 타입, NULL 허용 여부와 마스크 선언을 확인하세요.",
        "CONTRACT_COLUMN_CHANGED" => "기준과 달라진 열의 타입, NULL 허용 여부 및 마스크 선언을 대조하세요.",
        "CONTRACT_COLUMN_REMOVED" => "기준에 있던 열이 사라졌습니다. 열 삭제 또는 이름 변경 여부를 확인하세요.",
        "CONTRACT_REQUIRED_ADDED" => "새 필수 열은 기존 계약과 호환되지 않습니다. 변경 범위와 기준 계약을 별도로 검토하세요.",
        "CONTRACT_COLUMN_ADDED" => "선택 열이 추가됐습니다. 이 변경만으로는 차단되지 않습니다.",
        "CONTRACT_ROW_SHAPE" => "행의 속성과 선언한 열이 일치하지 않습니다. 누락되거나 추가된 필드를 확인하세요.",
        "CONTRACT_VALUE_TYPE" => "해당 값을 열에 선언된 타입으로 제공하세요. 숫자와 문자열을 구분하세요.",
        "CONTRACT_NULL_REQUIRED" => "필수 열의 NULL을 확인하고 누락 원인을 수정하세요.",
        "CONTRACT_LOW_SAMPLE" => "기준 또는 후보가 30행 미만입니다. NULL 비율 급증 비교는 보류하고 절대 상한만 적용합니다.",
        "CONTRACT_NULL_CAP" => "NULL 비율이 계약의 허용 상한을 넘었습니다. 누락된 값과 집계 범위를 확인하세요.",
        "CONTRACT_NULL_SPIKE" => "기준보다 NULL 비율이 10%p 이상 늘었습니다. 수집 또는 변환 과정에서 누락된 값을 확인하세요.",
        "V2_MANIFEST_REQUIRED" => "계약 검사는 v2 매니페스트가 필요합니다. 선택한 후보의 버전을 확인하세요.",
        "DUPLICATE_CASE" or "DUPLICATE_GOLD" => "사례 ID가 중복되었습니다. 사례와 정답이 일대일로 대응하도록 확인하세요.",
        "MISSING_GOLD" or "UNMATCHED_GOLD" => "사례와 정답의 ID를 대조하고 짝이 없는 항목을 확인하세요.",
        "DUPLICATE_ROLE" => "한 파일이 여러 역할을 맡고 있습니다. 각 역할의 경로를 분리하세요.",
        "DUPLICATE_SOURCE" or "SOURCE_REFERENCE" => "출처 목록과 사례별 출처 ID의 중복 및 참조 관계를 확인하세요.",
        "EMPTY_SPLIT" => "훈련·검증·시험 분할에 각각 한 건 이상의 사례가 필요합니다.",
        "GROUP_LEAKAGE" => "같은 그룹에 속한 사례를 한 분할에 배치하세요.",
        "INPUT_LEAKAGE" => "정규화한 입력이 여러 분할에서 반복됩니다. 중복을 제거하거나 같은 분할에 배치하세요.",
        "HASH_MISMATCH" => "선언된 해시와 파일이 다릅니다. 검토한 파일을 복원하고 변경 이력을 확인하세요.",
        "UNSAFE_PATH" => "허용된 상대 경로를 사용하고 링크, 상위 폴더 또는 예약 장치 이름을 제외하세요.",
        "FILE_READ" => "파일 유무, 읽기 권한과 크기 제한을 확인하세요.",
        "INVALID_JSON" or "INVALID_JSONL" => "JSON 구문과 중복 키를 확인하세요. JSONL은 빈 줄 없이 한 줄에 객체 하나만 둡니다.",
        "INVALID_UTF8" => "BOM 없는 UTF-8로 인코딩했는지 확인하세요.",
        "RECORD_COUNT" => "사례와 정답 파일의 행 수 제한을 확인하세요.",
        "SCHEMA" => "필수 필드와 값 형식, 허용되지 않은 추가 키를 확인하세요.",
        "SELF_REVIEW" => "사례 작성자와 다른 사람이 정답을 검토했는지 확인하세요.",
        "GOLD_APPROVAL" => "정답 검토 상태와 검토자 선언을 확인하세요.",
        "SOURCE_APPROVAL" => "출처 사용 권리와 승인 상태, 승인자 선언을 확인하세요.",
        _ => "해당 위치의 선언과 입력을 검토하세요."
    };
}
