using System.Reflection;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using InsureDataGate.Desktop;

internal static partial class Program
{
    private const string SyntheticPin = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";

    private static void ExerciseRechecks(string? folder)
    {
        var window = new ReviewWindow();
        var changes = Control<TabItem>(window, "ChangesTab");
        var grid = Control<DataGrid>(window, "RuleChanges");
        var summary = Control<TextBlock>(window, "ChangeSummary");
        var gates = Control<TextBlock>(window, "ChangeGates");
        var details = Control<TextBox>(window, "Details");
        var jump = Control<Button>(window, "OpenCurrentRule");
        var pin = Control<TextBox>(window, "ContractShaInput");
        var contractPath = typeof(ReviewWindow).GetField("contractPath", BindingFlags.NonPublic | BindingFlags.Instance)!;
        contractPath.SetValue(window, "local-test-contract.json");
        pin.Text = SyntheticPin;
        Call(window, "ContractChanged");

        var previous = Counts(warnings: 200, raw: 3);
        var rotated = Counts(warnings: 200, mask: 3);
        var redistributed = Counts(warnings: 202, mask: 1);
        var clean = Counts();
        Run(previous, retry: false);
        Hidden("An initial report is not a recheck.");
        Run(rotated);
        Layout(window, 1120, 700, folder, "recheck-turnover");
        Check(changes.IsSelected && grid.Items.Count == 3 && summary.Text.Contains("203") &&
              summary.Text.Contains("유지") && summary.Text.Contains("2개"),
            "Equal totals must not hide changed rules.");
        Expect("PII_UNMASKED", "미검출", 3, 0);
        Check(!jump.IsEnabled, "A disappeared rule has no current row to open.");
        Expect("PII_SUSPECTED", "동일", 200, 200);
        Expect("PII_MASK_INVALID", "신규", 0, 3);
        Check(jump.IsEnabled, "An added rule has current evidence.");
        jump.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        Check(Control<TabItem>(window, "IssuesTab").IsSelected &&
              Control<TextBox>(window, "FindingSearch").Text == "PII_MASK_INVALID" &&
              Control<DataGrid>(window, "Issues").Items.Count == 3, "Jump to matching current evidence.");
        Run(redistributed);
        Expect("PII_MASK_INVALID", "감소", 3, 1);
        Expect("PII_SUSPECTED", "증가", 200, 202);
        Check(grid.Items.Count == 2, "Compare only with the immediate predecessor.");
        Run(clean);
        Layout(window, 1120, 700, folder, "recheck-pass");
        Check(summary.Text.Contains("BLOCK → PASS") && gates.Text.Contains("개인정보 FAIL → PASS") &&
              Control<Button>(window, "ExportButton").IsEnabled, "Show fresh gate transitions without changing authorization.");
        Run(clean);
        Check(grid.Items.Count == 0 && summary.Text.Contains("0건 유지"), "Zero-event comparisons remain explicit.");

        // All 200 retained rows are outside the incomplete gate, including the omitted CHECK_NOT_RUN.
        var limited = Counts(errors: 200, raw: 4, incomplete: true);
        Run(limited);
        Layout(window, 1120, 700, folder, "recheck-partial");
        Expect("PII_UNMASKED", "보류", null, null);
        Expect("INPUT_LEAKAGE", "신규", 0, 200);
        Check(grid.Items.Count == 2 && gates.Text.Contains("개인정보 비교 보류") &&
              summary.Text.Contains("총계 비교 보류"), "Never count CHECK_NOT_RUN as a fix or compare partial totals.");
        Run(clean);
        Expect("PII_UNMASKED", "보류", null, null);
        Check(!details.Text.Contains("4건") && !details.Text.Contains("해결"), "No numeric improvement for an incomplete gate.");
        var zoom = Control<ComboBox>(window, "ZoomSelector");
        zoom.SelectedIndex = 2;
        Layout(window, 630, 1575, folder, "recheck-narrow");
        Check(grid.ActualWidth > 450 && grid.ActualHeight > 110 &&
              Control<ScrollViewer>(window, "Surface").ScrollableWidth == 0, "Narrow change grid must reflow.");
        zoom.SelectedIndex = 0;
        string archive = (string)typeof(ReviewWindow).GetField("reportJson", BindingFlags.NonPublic | BindingFlags.Instance)!.GetValue(window)!;
        Check(!archive.Contains("INPUT_LEAKAGE") && !archive.Contains("PII_UNMASKED") && !archive.Contains(SyntheticPin),
            "Archiving cannot retain the previous run or its credentials.");

        Call(window, "ContractChanged");
        Hidden("A changed contract immediately clears the comparison.");
        Run(previous);
        Hidden("Changing settings and then restoring them cannot resurrect history.");
        Run(clean, retry: false);
        Hidden("Opening the same manifest manually starts a fresh session.");
        Run(previous, path: "another-test-manifest.json");
        Hidden("A different input cannot inherit previous counts.");
        Clear(window);
        Present(window, clean, saved: true);
        Hidden("Archives have no comparison.");
        Run(previous);
        Hidden("An archive cannot seed a comparison.");
        Run(Counts(pinMismatch: true));
        Hidden("A valid-looking but mismatched pin must break the chain.");
        Run(clean);
        Hidden("Do not compare after a pin error.");
        pin.Text = "invalid";
        Call(window, "ContractChanged");
        Run(previous);
        Run(rotated);
        Hidden("A malformed pin cannot seed a comparison.");
        pin.Text = SyntheticPin;
        Call(window, "ContractChanged");
        Run(previous);
        Run(clean);
        Check(changes.IsSelected, "A new eligible pair can compare again.");
        Call(window, "BeginInspection", "synthetic.json", Call(window, "SelectedContract"), true);
        Call(window, "CancelInspection");
        Hidden("Cancellation discards pending comparison.");
        Run(clean);
        Hidden("No previous run survives cancellation.");
        try { Run(previous, wrongExit: true); throw new InvalidOperationException("Wrong exit code accepted."); }
        catch (TargetInvocationException error) when (error.InnerException is System.IO.InvalidDataException) { }
        Run(clean);
        Hidden("A checker protocol failure must break continuity.");
        foreach (var marker in new[] { "CONTRACT_LOW_SAMPLE", "CONTRACT_COLUMN_ADDED",
            "CONTRACT_COLUMN_REMOVED", "CONTRACT_COLUMN_CHANGED", "CONTRACT_REQUIRED_ADDED" })
        {
            Run(ContractCounts(marker));
            Expect("CONTRACT_NULL_CAP", "보류", null, null);
            Expect("CONTRACT_NULL_SPIKE", "보류", null, null);
            if (marker == "CONTRACT_COLUMN_ADDED") Layout(window, 1120, 700, folder, "recheck-profile");
            Expect(marker, "신규", 0, 1);
            Check(summary.Text.Contains("총계 비교 보류"), "No aggregate improvement across population changes.");
            Run(clean);
            Expect("CONTRACT_NULL_CAP", "보류", null, null);
            Expect("CONTRACT_NULL_SPIKE", "보류", null, null);
            Expect(marker, "미검출", 1, 0);
        }
        Run(ContractCounts(null));
        Expect("CONTRACT_NULL_CAP", "신규", 0, 1);
        Expect("CONTRACT_NULL_SPIKE", "신규", 0, 1);
        contractPath.SetValue(window, "new-contract.json");
        Run(previous);
        Hidden("Different contract files invalidate continuity even if their pins match.");
        Run(rotated);
        CheckAccent("Blocked", "A new failure must use the failure color.");
        Run(redistributed);
        CheckAccent("Warning", "An increased warning must use the warning color.");
        Run(clean);
        Run(ContractCounts("CONTRACT_COLUMN_ADDED"));
        CheckAccent("Teal", "An informational change should stay distinct from failure.");

        void CheckAccent(string resource, string why)
        {
            Layout(window, 1120, 700, null, "");
            var label = grid.Columns[3].GetCellContent(grid.Items[0]) as TextBlock;
            Check(label?.Foreground == window.FindResource(resource), why);
        }

        void Hidden(string why) =>
            Check(changes.Visibility == Visibility.Collapsed && grid.Items.Count == 0 &&
                string.IsNullOrEmpty(summary.Text) && string.IsNullOrEmpty(gates.Text), why);

        void Expect(string code, string label, int? before, int? after)
        {
            object row = grid.Items.Cast<object>().Single(item => (string?)Property(item, "Code") == code);
            grid.SelectedItem = row;
            Check((string?)Property(row, "Label") == label && (int?)Property(row, "Before") == before &&
                  (int?)Property(row, "After") == after && !details.Text.Contains("cases[") &&
                  !details.Text.Contains(".json") && !details.Text.Contains(SyntheticPin),
                "Each change must use total counts and contain no row, path or digest.");
        }

        static object? Property(object item, string property) => item.GetType().GetProperty(property)!.GetValue(item);

        void Run(JsonObject report, bool retry = true, string path = "synthetic.json", bool wrongExit = false)
        {
            var contract = Call(window, "SelectedContract");
            var prior = Call(window, "BeginInspection", path, contract, retry);
            int exitCode = report["status"]!.GetValue<string>() == "PASS" ? 0 : 1;
            Call(window, "CompleteInspection", report.ToJsonString(), path, wrongExit ? 2 : exitCode, contract, prior);
        }
    }

    private static JsonObject ContractCounts(string? marker)
    {
        var report = Counts();
        report["status"] = "BLOCK";
        report["checks"]!["contract"]!["status"] = "FAIL";
        report["manifest_sha256"] = null;
        report["contract_sha256"] = null;
        foreach (var code in new[] { marker, "CONTRACT_NULL_CAP", "CONTRACT_NULL_SPIKE" })
        {
            if (code is null) continue;
            var item = new JsonObject
            {
                ["gate"] = "CONTRACT", ["code"] = code, ["summary"] = code,
                ["location"] = "candidate.cases.columns[1]",
                ["severity"] = code is "CONTRACT_LOW_SAMPLE" or "CONTRACT_COLUMN_ADDED" ? "INFO" : "FAIL"
            };
            if (code != marker)
                item["metrics"] = new JsonObject
                {
                    ["baseline_rows"] = 30, ["candidate_rows"] = 30,
                    ["baseline_nulls"] = 0, ["candidate_nulls"] = 3
                };
            report["counts"]![code] = 1;
            report["events"]!.AsArray().Add(item);
        }
        return report;
    }

    private static JsonObject Counts(int warnings = 0, int raw = 0, int mask = 0, int errors = 0,
        bool incomplete = false, bool pinMismatch = false)
    {
        bool pass = errors + raw + mask == 0 && !incomplete && !pinMismatch;
        var counts = new JsonObject();
        var events = new JsonArray();
        var checks = new JsonObject();
        Gate("integrity", errors > 0, true);
        Gate("pii", raw + mask > 0, !incomplete && !pinMismatch);
        Gate("contract", pinMismatch, !pinMismatch);
        int total = 0;
        if (pinMismatch)
        {
            Add("CONTRACT", "CHECK_NOT_RUN", 1, "checks.contract");
            Add("CONTRACT", "CONTRACT_PIN_MISMATCH", 1, "contract");
        }
        Add("INTEGRITY", "INPUT_LEAKAGE", errors, "cases[1].input");
        if (incomplete || pinMismatch) Add("PII", "CHECK_NOT_RUN", 1, "checks.pii");
        Add("PII", "PII_MASK_INVALID", mask, "cases[1].attributes[1]", "EMAIL");
        Add("PII", "PII_SUSPECTED", warnings, "cases[2].input", "KR_ACCOUNT");
        Add("PII", "PII_UNMASKED", raw, "gold[4].expected", "KR_MOBILE");
        return new JsonObject
        {
            ["schema_version"] = "insuredatagate.report.v2", ["policy_version"] = "insuredatagate.policy.v1",
            ["status"] = pass ? "PASS" : "BLOCK", ["checks"] = checks, ["events"] = events, ["counts"] = counts,
            ["omitted_events"] = total - events.Count, ["contract_sha256"] = pass ? SyntheticPin : null,
            ["manifest_sha256"] = pass ? new string('a', 64) : null
        };
        void Gate(string key, bool failed, bool complete) => checks[key] = new JsonObject
        {
            ["coverage_complete"] = complete, ["status"] = failed ? "FAIL" : complete ? "PASS" : "NOT_RUN"
        };
        void Add(string gate, string code, int count, string location, string? kind = null)
        {
            if (count == 0) return;
            counts[code] = (counts[code]?.GetValue<int>() ?? 0) + count;
            total += count;
            for (int i = 0; i < count && events.Count < 200; i++)
            {
                var finding = new JsonObject
                {
                    ["gate"] = gate, ["code"] = code, ["location"] = location,
                    ["severity"] = code == "PII_SUSPECTED" ? "WARN" : "FAIL",
                    ["summary"] = kind is null ? code : $"[REDACTED:{kind}]"
                };
                if (kind is not null) finding["kind"] = kind;
                events.Add(finding);
            }
        }
    }
}
