using System.Reflection;
using System.IO;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using InsureDataGate.Desktop;

internal static partial class Program
{
    [STAThread]
    private static void Main(string[] args)
    {
        // Exercise real WPF controls, without a display, external files or a checker process.
        var window = new ReviewWindow();
        var folder = args is ["--render", var directory, ..] ? directory : null;
        Layout(window, 1120, 700, folder, "ready");
        var verdict = Control<Border>(window, "VerdictBand");
        var launch = Control<Button>(window, "OpenManifestButton");
        var startOver = Control<Button>(window, "NewInspectionButton");
        var art = Control<Image>(window, "VerificationArtwork");
        var instruction = Control<TextBlock>(window, "StartMessage").Text;
        Check(instruction.Contains("매니페스트") && instruction.Contains("Ctrl+O"),
            "The drop target must identify the manifest, not any JSON document.");
        var pinHelp = Control<TextBlock>(window, "PinHelp").Text;
        Check(pinHelp.Contains("64자") && pinHelp.Contains("검사") && pinHelp.Contains("대조"),
            "Explain when the contract is matched and why the pin needs 64 characters.");
        Check(Control<TextBlock>(window, "LegacyHelp").Text.Contains("해제"),
            "Explain how to return to a v1 inspection with a contract selected.");
        Check(verdict.Visibility == Visibility.Collapsed &&
              Control<Border>(window, "ExportBand").Visibility == Visibility.Collapsed,
              "The welcome page must not show empty verdicts or inactive export tools.");
        Check(art.Source is BitmapSource { PixelWidth: > 300 } && art.ActualHeight > 135 &&
              launch.ActualWidth > 260 && launch.ActualHeight >= 44,
              "Desktop welcome needs its packaged artwork and a full-width primary action.");
        var hash = Control<TextBox>(window, "ContractShaInput");
        hash.Text = new string('x', 64);
        Check(Control<TextBlock>(window, "PinHint").Text.Contains("16진수"),
              "A malformed pin must be explained before inspection.");
        hash.Text = new string('a', 64);
        Check(Control<TextBlock>(window, "PinHint").Text.Contains("형식"),
              "Only format is checked while typing.");
        hash.Clear();
        Layout(window, 630, 365, folder, "ready-narrow");
        Check(Control<TextBlock>(window, "CompactPrivacy").Visibility == Visibility.Visible,
              "Small screens must retain the synthetic-only warning.");
        Check(Control<ScrollViewer>(window, "Surface").ScrollableWidth == 0 &&
              launch.ActualWidth > 260, "Setup must reflow without horizontal scrolling.");
        var report = Block();
        var details = Control<TextBox>(window, "Details");
        var issues = Control<DataGrid>(window, "Issues");
        var search = Control<TextBox>(window, "FindingSearch");
        Present(window, report);
        Layout(window, 1120, 700, folder, "blocked");
        Check(Control<TextBlock>(window, "Status").Text.Contains("경고 200건"),
            "The verdict and severity filter must use the same word for warnings.");
        Check(verdict.Visibility == Visibility.Visible &&
              Control<Border>(window, "ExportBand").Visibility == Visibility.Visible &&
              startOver.IsEnabled, "The review page must show its verdict and return action.");
        startOver.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        Check(Control<TextBlock>(window, "Status").Text == instruction,
            "The new inspection action must restore the manifest instruction.");
        Check(Control<Grid>(window, "Welcome").Visibility == Visibility.Visible &&
              !Control<Button>(window, "ExportButton").IsEnabled && issues.Items.Count == 0,
              "Returning to setup must clear prior findings and export state.");
        Present(window, report);
        Layout(window, 1120, 700, null, "restored");
        Check(details.Text.Contains("PII_UNMASKED") && details.Text.Contains("마스킹"),
            "First selected row should explain the actual failure even when all 200 locations are warnings.");
        Check(details.Text.Contains("위치 생략") && !details.Text.Contains("cases["),
            "Do not manufacture evidence for a rule with no retained coordinates.");
        Check(Control<TextBlock>(window, "FindingCount").Text.Contains("203"), "Count includes all occurrences.");
        search.Text = "pii_unmasked";
        Check(issues.Items.Count == 1 && details.Text.Contains("3건"), "Search includes omitted rules.");
        search.Text = "kr_account";
        Check(issues.Items.Count == 200 && details.Text.Contains("[REDACTED:KR_ACCOUNT]"), "Search includes PII kind.");
        search.Text = "";
        var gate = Control<ComboBox>(window, "GateFilter");
        var severity = Control<ComboBox>(window, "SeverityFilter");
        Check(severity.SelectedItem is ComboBoxItem { Content: "모든 판정" },
            "The severity filter must be distinct from the PII type selector.");
        gate.SelectedValue = "CONTRACT";
        Check(issues.Items.Count == 0 && !details.Text.Contains("[REDACTED:"), "No stale evidence on empty filter.");
        gate.SelectedValue = "PII";
        severity.SelectedValue = "FAIL";
        Check(issues.Items.Count == 1 && details.Text.Contains("PII_UNMASKED"), "Gate and severity intersect.");
        severity.SelectedValue = "WARN";
        search.Text = "cases[11].input";
        Check(issues.Items.Count == 1 && details.Text.Contains("cases[11].input"), "Search refines gate and severity.");
        Check(!Control<Button>(window, "ExportButton").IsEnabled, "Filters cannot unlock export.");
        Layout(window, 1120, 700, folder, "filtered");
        var zoom = Control<ComboBox>(window, "ZoomSelector");
        zoom.SelectedIndex = 2;
        Layout(window, 630, 365, folder, "large-type");
        var viewport = Control<ScrollViewer>(window, "Surface");
        Check(viewport.ScrollableHeight > 0 && viewport.ScrollableWidth == 0,
            "Large text should reflow without sideways scrolling.");
        var summary = Control<TextBlock>(window, "Summary");
        Check(summary.ActualHeight > 1.7 * summary.FontSize && summary.TextTrimming == TextTrimming.None,
            "Show the full coverage summary at 150%, including unavailable PII counts.");
        zoom.SelectedIndex = 0;
        Check(!Control<Button>(window, "SaveButton").IsEnabled, "A saved report must stay read-only.");
        var retry = Control<Button>(window, "RecheckButton");
        Check(!retry.IsEnabled, "Saved report cannot point to a manifest.");
        Check(Control<TextBlock>(window, "PiiState").Text == "FAIL" &&
              Control<TextBlock>(window, "ContractState").Text == "PASS", "Gate states remain distinct.");
        Clear(window);
        Present(window, report, saved: false);
        Check(retry.IsEnabled && Control<Button>(window, "SaveButton").IsEnabled,
            "Live BLOCK allows rechecking and saving, never exporting.");
        Check(search.Text == "" && issues.Items.Count == 201, "Rechecking resets filters.");
        Call(window, "SetBusy", true);
        Check(!retry.IsEnabled, "No parallel rechecks.");
        Call(window, "SetBusy", false);
        Clear(window);
        Check(!retry.IsEnabled && !Control<Button>(window, "ExportButton").IsEnabled,
            "Switching reports discards previous rights.");
        var pass = JsonNode.Parse("""
            {"schema_version":"insuredatagate.report.v1","dataset_id":"demo","version":"1",
             "manifest_sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
             "status":"PASS","issues":[],"files":[]}
            """)!.AsObject();
        Present(window, pass, saved: false);
        Layout(window, 1120, 700, folder, "pass");
        var export = Control<Button>(window, "ExportButton");
        Check(retry.IsEnabled && export.IsEnabled, "Live v1 PASS stays exportable.");
        var heading = Control<TextBlock>(window, "VerdictTitle");
        var icon = Control<TextBlock>(window, "VerdictIcon");
        var liveIcon = icon.Text;
        Check(heading.Text == "검사 통과", "Live PASS should be explicit.");
        Call(window, "ContractChanged");
        Check(heading.Text == "재검사 필요" && icon.Text != liveIcon,
            "The headline and icon must not indicate a current PASS after invalidation.");
        Check(!export.IsEnabled && retry.IsEnabled && window.Title.Contains("재검사") &&
              Control<TextBlock>(window, "ValidationState").Text.Contains("이전"),
            "Contract change must visibly invalidate a stale PASS.");
        Clear(window);
        Present(window, pass);
        Check(heading.Text.Contains("보관") && icon.Text != liveIcon,
            "An archived PASS must be clearly historical in the primary heading.");
        Call(window, "ContractChanged");
        Check(!export.IsEnabled && !retry.IsEnabled && !Control<Button>(window, "SaveButton").IsEnabled &&
              Control<TextBlock>(window, "ValidationState").Text.Contains("보관"),
            "Changing a contract cannot activate or re-label an archive.");
        if (args is [.., "--demo", var demo]) ExerciseGateDemo(window, demo, folder);
        ExerciseRechecks(folder);
        ExercisePiiKinds(folder);
        Console.WriteLine("Workspace smoke passed.");
    }

    // Optional bridge to the actual CLI reports generated from examples/gate-demo.
    private static void ExerciseGateDemo(ReviewWindow window, string demo, string? folder)
    {
        const string currentPin = "ff4265759022d9fd4caad12aa12cd5d6511c7d80f0a190ca6b04a9bfcf0c3558";
        const string pastPin = "6f68c2584755e836731b5a25a0838ca4705233939367733f1c06000d19b2e52b";
        var details = Control<TextBox>(window, "Details");
        var pin = Control<TextBox>(window, "ContractShaInput");
        var export = Control<Button>(window, "ExportButton");
        foreach (var (name, contractFile, contractPin, code, pass) in new[]
        {
            ("gate-pass", "contract.json", currentPin, "CONTRACT_COLUMN_ADDED", true),
            ("gate-spike", "contrast.json", pastPin, "CONTRACT_NULL_SPIKE", false),
            ("gate-pin", "contract.json", pastPin, "CONTRACT_PIN_MISMATCH", false)
        })
        {
            Clear(window);
            var report = File.ReadAllText(Path.Combine(demo, name + ".json"));
            typeof(ReviewWindow).GetField("contractPath", BindingFlags.NonPublic | BindingFlags.Instance)!
                .SetValue(window, contractFile);
            pin.Text = contractPin;
            Call(window, "ContractChanged");
            if (pass)
            {
                Control<Button>(window, "NewInspectionButton").RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                Layout(window, 1120, 700, folder, "ready-contract");
                Check(pin.LineCount == 1, "The full desktop pin must fit without an orphaned suffix.");
                Check(pin.Text == currentPin && pin.ExtentWidth <= pin.ViewportWidth + 1 &&
                      pin.ExtentHeight <= pin.ViewportHeight + 1 &&
                      Control<Button>(window, "ClearContractButton").IsEnabled &&
                      Control<TextBlock>(window, "PinHint").Text.Contains("형식"),
                    "Show the complete public demo pin and distinguish syntax from contract validation.");
            }
            var contract = Call(window, "SelectedContract");
            Call(window, "ShowReport", report, "manifest.json", false, pass ? 0 : 1, contract);
            Layout(window, 1120, 700, folder, name);
            var chart = Control<Border>(window, "RateChart");
            Check((chart.Visibility == Visibility.Visible) == (name == "gate-spike"),
                "Only a selected rule with validated metrics can show the rate chart.");
            if (name == "gate-spike")
            {
                Check(Control<ProgressBar>(window, "BaselineRate").Value == 0 &&
                      Control<ProgressBar>(window, "CandidateRate").Value == 10 &&
                      Control<ProgressBar>(window, "CandidateRate").Maximum == 100 &&
                      Control<TextBlock>(window, "RateDelta").Text.Contains("+10.00"),
                    "NULL rates need a fixed 0–100 scale and percentage-point difference.");
                var findings = Control<DataGrid>(window, "Issues");
                findings.SelectedIndex = 1;
                Check(chart.Visibility == Visibility.Collapsed, "Never retain a previous rule's metrics.");
                findings.SelectedIndex = 0;
            }
            Check(export.IsEnabled == pass && details.Text.Contains(code) &&
                  Control<TextBlock>(window, "IntegrityState").Text == "PASS",
                "Demo report must prioritize the cause over information or incomplete checks.");
            if (name == "gate-spike")
            {
                Check(details.Text.Contains("0 / 30") && details.Text.Contains("3 / 30"),
                    "Display the exact NULL counts.");
                Check(details.ExtentHeight <= details.ViewportHeight + 1,
                    "The normal-size NULL comparison must fit with counts and next action visible.");
                var search = Control<TextBox>(window, "FindingSearch");
                search.Text = "선택 열 추가";
                Check(chart.Visibility == Visibility.Collapsed && details.Text.Contains("CONTRACT_COLUMN_ADDED"),
                    "Korean search must replace the previous chart with evidence for the matching rule.");
            }
            Clear(window);
            Call(window, "ShowReport", report, "archive.json", true, -1, null);
            Check(Control<TextBlock>(window, "VerdictTitle").Text.Contains("보관"),
                "An archived v2 result must be labeled as historical.");
            Check(!export.IsEnabled && !Control<Button>(window, "RecheckButton").IsEnabled &&
                  !Control<Button>(window, "SaveButton").IsEnabled,
                "No live rights survive an archive transition.");
        }
    }

    private static void Layout(ReviewWindow window, int width, int height, string? folder, string name)
    {
        var surface = (FrameworkElement)window.Content;
        for (int pass = 0; pass < 2; pass++)
        {
            surface.Measure(new Size(width, height));
            surface.Arrange(new Rect(0, 0, width, height));
            surface.UpdateLayout();
            window.Dispatcher.Invoke(() => { }, DispatcherPriority.ApplicationIdle);
        }
        var area = Control<Grid>(window, "ReviewArea");
        if (area.Visibility == Visibility.Visible)
        {
            Check(area.ActualHeight >= 210 && Control<TextBox>(window, "Details").ActualHeight > 100,
                "Review and evidence must remain readable.");
            var grid = Control<DataGrid>(window, "Issues");
            if (grid.Items.Count > 0 && Control<TabItem>(window, "IssuesTab").IsSelected)
                Check(grid.Columns[1].ActualWidth >= 160 && grid.Columns[2].ActualWidth >= 120 &&
                      grid.Columns.Sum(column => column.ActualWidth) > grid.ActualWidth * .85,
                    "Rule and location columns must fill the grid.");
        }
        Check(Control<ScrollViewer>(window, "Surface").Background != null, "The complete surface must have paper.");
        if (folder is null) return;
        var bitmap = new RenderTargetBitmap(width, height, 96, 96, PixelFormats.Pbgra32);
        bitmap.Render(surface);
        var png = new PngBitmapEncoder();
        png.Frames.Add(BitmapFrame.Create(bitmap));
        using var output = new FileStream(Path.Combine(folder, name + ".png"), FileMode.CreateNew);
        png.Save(output);
    }

    private static JsonObject Block()
    {
        var report = JsonNode.Parse("""
            {
              "schema_version":"insuredatagate.report.v2", "status":"BLOCK",
              "checks":{
                "integrity":{"status":"PASS","coverage_complete":true},
                "pii":{"status":"FAIL","coverage_complete":true},
                "contract":{"status":"PASS","coverage_complete":true}
              },
              "events":[], "counts":{"PII_SUSPECTED":200,"PII_UNMASKED":3}, "omitted_events":3,
              "manifest_sha256":null, "contract_sha256":null, "policy_version":"insuredatagate.policy.v1"
            }
            """)!.AsObject();
        var events = report["events"]!.AsArray();
        for (int row = 1; row <= 200; row++)
            events.Add(JsonSerializer.SerializeToNode(new
            {
                gate = "PII", code = "PII_SUSPECTED", severity = "WARN", kind = "KR_ACCOUNT",
                location = $"cases[{row}].input", summary = "[REDACTED:KR_ACCOUNT]"
            }));
        return report;
    }

    private static T Control<T>(ReviewWindow window, string name) where T : FrameworkElement =>
        window.FindName(name) as T ?? throw new InvalidOperationException($"Control not found: {name}");

    private static void Present(ReviewWindow window, JsonObject report, bool saved = true)
    {
        int exitCode = saved ? -1 : report["status"]!.GetValue<string>() == "PASS" ? 0 : 1;
        Call(window, "ShowReport", report.ToJsonString(), "synthetic.json", saved, exitCode, null);
        Call(window, "SetBusy", false);
    }

    private static void Clear(ReviewWindow window) => Call(window, "ClearResult");

    private static object? Call(ReviewWindow window, string method, params object?[] arguments) =>
        typeof(ReviewWindow).GetMethod(method, BindingFlags.NonPublic | BindingFlags.Instance)!
            .Invoke(window, arguments);

    private static void Check(bool condition, string message)
    {
        if (!condition) throw new InvalidOperationException(message);
    }
}
