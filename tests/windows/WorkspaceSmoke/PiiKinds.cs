using System.Reflection;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using InsureDataGate.Desktop;

internal static partial class Program
{
    private static void ExercisePiiKinds(string? folder)
    {
        var window = new ReviewWindow();
        var args = typeof(ReviewWindow).GetMethod("CheckerArguments", BindingFlags.NonPublic | BindingFlags.Static)!;
        string[] Arguments(string verb) => (string[])args.Invoke(null,
            ["manifest.json", Call(window, "SelectedContract"), new[] { verb }])!;
        Check(!Arguments("check").Contains("--pii-breakdown"), "Legacy check keeps its argument list.");
        typeof(ReviewWindow).GetField("contractPath", BindingFlags.NonPublic | BindingFlags.Instance)!
            .SetValue(window, "test-contract.json");
        Control<TextBox>(window, "ContractShaInput").Text = SyntheticPin;
        Call(window, "ContractChanged");
        Check(Arguments("check").Count(arg => arg == "--pii-breakdown") == 1 &&
              !Arguments("export-inputs").Contains("--pii-breakdown"), "Only contracted checks request type counts.");

        var kinds = Control<DataGrid>(window, "PiiKinds");
        var tab = Control<TabItem>(window, "PiiTab");
        var details = Control<TextBox>(window, "Details");
        var issues = Control<DataGrid>(window, "Issues");
        var changes = Control<DataGrid>(window, "RuleChanges");
        var summary = Control<TextBlock>(window, "ChangeSummary");
        var gates = Control<TextBlock>(window, "ChangeGates");
        var jump = Control<Button>(window, "OpenCurrentRule");
        var zoom = Control<ComboBox>(window, "ZoomSelector");
        var typed = TypedReport("EMAIL", 300, mobile: 5, mask: 1, warnings: 2);
        Present(window, typed);
        Check(tab.Visibility == Visibility.Visible && kinds.Items.Count == 4,
            "Provide a row per observed rule and kind including omitted-only kinds.");
        tab.IsSelected = true;
        SelectKind("PII_UNMASKED", "EMAIL", 300, 197, 103);
        Layout(window, 1120, 700, folder, "pii-counts");
        Check(kinds.Columns[2].Header is "탐지" && details.Text.Contains("탐지 300건"),
            "The type table and its evidence must identify detection counts consistently.");
        Check(jump.IsEnabled && details.Text.Contains("이메일") && details.Text.Contains("103건"),
            "Summarize observed and omitted evidence for the selected kind.");
        SelectKind("PII_UNMASKED", "KR_MOBILE", 5, 0, 5);
        Check(!jump.IsEnabled && !details.Text.Contains("cases[") && !details.Text.Contains("gold["),
            "An omitted-only type cannot borrow evidence from another type.");
        zoom.SelectedIndex = 2;
        Layout(window, 630, 1575, folder, "pii-counts-narrow");
        Check(kinds.ActualHeight >= 160 && kinds.Columns.Sum(c => c.ActualWidth) <= kinds.ActualWidth + 1,
            "The kind review fits the narrow workspace at 150%.");
        zoom.SelectedIndex = 0;
        SelectKind("PII_MASK_INVALID", "EMAIL", 1, 1, 0);
        SelectKind("PII_SUSPECTED", "KR_ACCOUNT", 2, 2, 0);
        SelectKind("PII_UNMASKED", "EMAIL", 300, 197, 103);
        jump.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        Check(Control<TabItem>(window, "IssuesTab").IsSelected && issues.Items.Count == 197 &&
            issues.Items.Cast<object>().All(row => Read(row, "PiiKind") as string == "EMAIL" &&
                Read(row, "Code") as string == "PII_UNMASKED") &&
            !Control<Button>(window, "ExportButton").IsEnabled, "Show only relevant retained locations on drill.");
        Clear(window);
        Present(window, Counts(raw: 300));
        Check(tab.Visibility == Visibility.Collapsed && kinds.Items.Count == 0 &&
            Control<TextBlock>(window, "Summary").Text.Contains("유형 집계 없음"),
            "Never derive a breakdown from a truncated legacy report.");

        Run(TypedReport("EMAIL", 300), false);
        Run(TypedReport("KR_MOBILE", 300));
        Layout(window, 1120, 700, folder, "pii-turnover");
        Check(summary.Text.Contains("300건 유지") && !summary.Text.Contains("600") &&
              changes.Items.Count == 2, "Type turnover must remain visible without counting the parent again.");
        SelectChange("EMAIL", 300, 0, "미검출");
        Check(!jump.IsEnabled && details.Text.Contains("이메일"), "Disappeared kinds cannot open a current location.");
        Check(details.Text.Contains("이 유형") && !details.Text.Contains("이 규칙의 보고 건수가 0"),
            "An absent kind is not an absent rule.");
        SelectChange("KR_MOBILE", 0, 300, "신규");
        Check(jump.IsEnabled && details.Text.Contains("휴대전화번호"), "New kinds can open available locations.");
        Check(details.Text.Contains("이 유형") && !details.Text.Contains("이 규칙이 보고되지"),
            "An added kind is not an added rule.");
        jump.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        Check(issues.Items.Count == 200 && details.Text.Contains("KR_MOBILE"), "Drill from F5 to current locations.");
        Run(TypedReport("EMAIL", 300, mobile: 5));
        SelectChange("KR_MOBILE", 300, 5, "감소");
        Check(!jump.IsEnabled, "A present kind without coordinates cannot open unrelated findings.");
        Run(Counts(raw: 305));
        Check(gates.Text.Contains("유형 비교 보류") && changes.Items.Cast<object>()
            .All(row => Read(row, "PiiKind") is null), "Do not compare unknown type distributions.");
        Run(TypedReport("EMAIL", 300));
        Check(gates.Text.Contains("유형 비교 보류"), "A legacy predecessor cannot seed kinds.");
        Run(TypedReport("KR_MOBILE", 300, incomplete: true));
        Check(gates.Text.Contains("개인정보 비교 보류") && changes.Items.Count > 0 &&
            changes.Items.Cast<object>().All(row => Read(row, "Before") is null &&
                Read(row, "After") is null && Read(row, "Label") as string == "보류"),
            "Incomplete scans cannot show numeric improvement for any type.");
        Clear(window);
        Check(kinds.Items.Count == 0 && changes.Items.Count == 0, "Clear all previous type counts on session change.");

        static object? Read(object row, string name) => row.GetType().GetProperty(name)!.GetValue(row);
        void SelectKind(string code, string kind, int count, int retained, int omitted)
        {
            var item = kinds.Items.Cast<object>().Single(row => Read(row, "Code") as string == code &&
                Read(row, "PiiKind") as string == kind);
            kinds.SelectedItem = item;
            Check((int?)Read(item, "Count") == count && (int?)Read(item, "Retained") == retained &&
                (int?)Read(item, "Omitted") == omitted, "Exact type totals, retained and omitted counts.");
        }
        void SelectChange(string kind, int before, int after, string label)
        {
            var item = changes.Items.Cast<object>().Single(row => Read(row, "PiiKind") as string == kind);
            changes.SelectedItem = item;
            Check((int?)Read(item, "Before") == before && (int?)Read(item, "After") == after &&
                Read(item, "Label") as string == label, "Type-aware F5 counts.");
        }
        void Run(JsonObject report, bool retry = true)
        {
            var contract = Call(window, "SelectedContract");
            var prior = Call(window, "BeginInspection", "synthetic.json", contract, retry);
            Call(window, "CompleteInspection", report.ToJsonString(), "synthetic.json", 1, contract, prior);
        }
    }

    private static JsonObject TypedReport(string kind, int count, int mobile = 0,
        int mask = 0, int warnings = 0, bool incomplete = false)
    {
        var report = Counts(raw: count + mobile, mask: mask, warnings: warnings, incomplete: incomplete);
        var raw = new JsonObject { [kind] = count };
        if (mobile != 0) raw["KR_MOBILE"] = mobile;
        var totals = new JsonObject { ["PII_UNMASKED"] = raw };
        if (mask > 0) totals["PII_MASK_INVALID"] = new JsonObject { ["EMAIL"] = mask };
        if (warnings > 0) totals["PII_SUSPECTED"] = new JsonObject { ["KR_ACCOUNT"] = warnings };
        report["pii_counts"] = totals;
        int row = 0;
        foreach (var item in report["events"]!.AsArray())
        {
            if (item!["code"]!.GetValue<string>() != "PII_UNMASKED") continue;
            item["kind"] = kind;
            item["summary"] = $"[REDACTED:{kind}]";
            item["location"] = $"gold[{++row}].expected";
        }
        return report;
    }
}
