namespace InsureDataGate.Desktop;

// A retained location describes a finding, not a unique row or person.
internal sealed record PiiTally(string Code, string PiiKind, int Count, int Retained)
{
    public int Omitted => Count - Retained;
    public string Title => KindName(PiiKind);
    public string Severity => InspectionReportV2.Severity(Code);
    public string Label => Code switch
    {
        "PII_UNMASKED" => "미마스킹",
        "PII_MASK_INVALID" => "마스크 오류",
        _ => "의심 경고"
    };

    public static string KindName(string kind) => kind switch
    {
        "KR_MOBILE" => "휴대전화번호",
        "KR_RRN" => "주민등록번호",
        "KR_ACCOUNT" => "계좌번호",
        "EMAIL" => "이메일",
        "PAN" => "카드번호",
        _ => throw new ArgumentOutOfRangeException(nameof(kind))
    };

    public static PiiTally[] FromReport(InspectionReportV2 report)
    {
        if (report.PiiCounts is null) return [];
        var retained = report.Events.ToLookup(item => (item.Code, item.Kind));
        return report.PiiCounts.SelectMany(rule => rule.Value.Select(kind =>
                new PiiTally(rule.Key, kind.Key, kind.Value, retained[(rule.Key, kind.Key)].Count())))
            .OrderBy(row => row.Severity == "WARN").ThenByDescending(row => row.Count).ToArray();
    }

    public string Evidence()
    {
        string action = Retained > 0 ? "Enter 키로 확인 가능한 위치를 엽니다." :
            "이 유형은 기록된 위치가 없습니다. 보고서에 전체 검사 중 앞선 200건의 위치만 남습니다.";
        return $"{Title}  ·  {Label}\n{Code}   [REDACTED:{PiiKind}]\n\n" +
            $"관찰 {Count:N0}건  ·  위치 {Retained:N0}건  ·  생략 {Omitted:N0}건\n\n" +
            $"{ReviewItem.Guidance(Code)}\n\n{action}";
    }
}
