using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using System.Windows.Input;
using System.Windows.Media;
using Microsoft.Win32;

namespace InsureDataGate.Desktop;

public partial class ReviewWindow : Window
{
    private const int ReportLimit = 32 * 1024 * 1024;
    private const string Caption = "InsureDataGate — 데이터 출고 검토";
    private const string EmptyDetails = "목록에서 검사 항목이나 확인한 파일을 선택하세요.";
    private static readonly UTF8Encoding Utf8 = new(false, true);
    private static readonly JsonSerializerOptions ReportOptions = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower, MaxDepth = 12
    };
    private CancellationTokenSource? inspection;
    private string? reportJson;
    private string? verdict;
    private string? snapshot;
    private string? captionIdentity;
    private string? contractPath;
    // A recheck can use a live selection but never a path recovered from an archive.
    private string? liveManifest;
    private ExportInput? liveExport;
    private (ContractInput Contract, RecheckSummary Summary)? liveComparison;
    private ICollectionView? findings;
    private int findingTotal;
    private int inspectionGeneration;
    private bool unsaved, exporting, v2Report;

    public ReviewWindow()
    {
        InitializeComponent();
        Loaded += (_, _) => ContractButton.Focus();
    }

    private void OnNewInspection(object sender, RoutedEventArgs e)
    {
        if (IsBusy || !CanDiscard()) return;
        ClearResult();
        Title = Caption;
        Status.Text = "JSON 파일을 이 창에 놓거나 Ctrl+O로 여세요.";
        SetBusy(false);
        ContractButton.Focus();
    }

    private async void OnOpenManifest(object sender, RoutedEventArgs e) => await PickManifest();
    private void OnOpenReport(object sender, RoutedEventArgs e) => PickReport();
    private void OnSaveReport(object sender, RoutedEventArgs e) => SaveReport();
    private void OnCancel(object sender, RoutedEventArgs e) => CancelInspection();
    private async void OnRecheck(object sender, RoutedEventArgs e) => await Recheck();

    private async Task Recheck()
    {
        if (!IsBusy && liveManifest is { } manifest) await CheckManifest(manifest, recheck: true);
    }

    private void OnSelectContract(object sender, RoutedEventArgs e)
    {
        if (IsBusy) return;
        var dialog = new OpenFileDialog { Title = "검토한 계약 파일 선택", Filter = "JSON 계약 (*.json)|*.json" };
        if (dialog.ShowDialog(this) != true) return;
        if (!IsLocalFixedPath(dialog.FileName))
        {
            Status.Text = "로컬 고정 드라이브에서 계약 파일을 선택하세요.";
            return;
        }
        contractPath = dialog.FileName;
        ContractChanged();
    }

    private void OnClearContract(object sender, RoutedEventArgs e)
    {
        if (IsBusy) return;
        contractPath = null;
        if (ContractShaInput.Text.Length == 0) ContractChanged();
        else ContractShaInput.Clear();
    }

    private void OnContractHashChanged(object sender, TextChangedEventArgs e)
    {
        if (PinHint is not null)
        {
            string pin = ContractShaInput.Text;
            bool valid = InspectionReportV2.IsHash(pin);
            bool malformed = pin.Length > 64 ||
                pin.Any(ch => ch is not (>= '0' and <= '9' or >= 'a' and <= 'f'));
            PinHint.Text = valid ? "형식 확인됨" :
                malformed ? "소문자 16진수 64자 필요" : $"{pin.Length} / 64";
            PinHint.Foreground = (Brush)FindResource(valid ? "Teal" : malformed ? "Blocked" : "Muted");
        }
        if (IsLoaded) ContractChanged();
    }

    private ContractInput SelectedContract() => new(contractPath,
        ContractShaInput.Text.Length == 0 ? null : ContractShaInput.Text);

    private void ContractChanged()
    {
        inspectionGeneration++;
        liveExport = null;
        ContractSelection.Text = contractPath is null ? "계약 미선택"
            : InspectionReportV2.IsHash(ContractShaInput.Text) ? "계약과 기대 해시 입력됨" : "기대 해시 필요";
        if (liveManifest is not null)
        {
            InvalidateExport();
            Status.Text = "계약 설정이 바뀌었습니다. F5로 같은 매니페스트를 다시 검사하세요.";
        }
        SetBusy(IsBusy);
    }

    private void CancelInspection()
    {
        inspectionGeneration++;
        inspection?.Cancel();
    }

    private async void OnKey(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.Escape && inspection is not null)
        {
            CancelInspection();
            e.Handled = true;
        }
        else if (Keyboard.Modifiers == (ModifierKeys.Control | ModifierKeys.Shift) && e.Key == Key.O)
        {
            e.Handled = true;
            PickReport();
        }
        else if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.O)
        {
            e.Handled = true;
            await PickManifest();
        }
        else if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.S)
        {
            e.Handled = true;
            SaveReport();
        }
        else if (Keyboard.Modifiers == ModifierKeys.None && e.Key == Key.F5)
        {
            e.Handled = true;
            await Recheck();
        }
        else if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.F && FindingSearch.IsEnabled)
        {
            e.Handled = true;
            ResultsTabs.SelectedIndex = 0;
            FindingSearch.Focus();
            FindingSearch.SelectAll();
        }
        else if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.D && ChangesTab.Visibility == Visibility.Visible)
        {
            e.Handled = true;
            ChangesTab.IsSelected = true;
            RuleChanges.Focus();
        }
        else if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.I && PiiTab.Visibility == Visibility.Visible)
        {
            e.Handled = true;
            PiiTab.IsSelected = true;
            PiiKinds.Focus();
        }
        else if (Keyboard.Modifiers == ModifierKeys.None && e.Key == Key.Enter &&
            (PiiKinds.IsKeyboardFocusWithin || RuleChanges.IsKeyboardFocusWithin))
        {
            e.Handled = true;
            OpenEvidence();
        }
    }

    private void OnZoom(object sender, SelectionChangedEventArgs e)
    {
        double scale = ZoomSelector.SelectedIndex switch { 1 => 1.25, 2 => 1.5, _ => 1 };
        FontSize = 14 * scale;
        if (IsInitialized) ArrangeWorkspace();
    }

    private void OnWorkspaceSize(object sender, SizeChangedEventArgs e) => ArrangeWorkspace();

    private void ArrangeWorkspace()
    {
        double scale = FontSize / 14;
        bool stacked = Workspace.ActualWidth < 890 * scale;
        bool setup = Welcome.Visibility == Visibility.Visible;
        Workspace.MinHeight = (setup ? (stacked ? 660 : 640) : (stacked ? 1050 : 650)) * scale;
        Intro.Visibility = stacked ? Visibility.Collapsed : Visibility.Visible;
        CompactPrivacy.Visibility = stacked ? Visibility.Visible : Visibility.Collapsed;
        Grid.SetColumn(StartPanel, stacked ? 0 : 1);
        Grid.SetColumnSpan(StartPanel, stacked ? 2 : 1);
        StartPanel.Padding = stacked ? new Thickness(22, 24, 22, 24) : new Thickness(42, 32, 42, 32);
        StartPanel.CornerRadius = stacked ? new CornerRadius(18) : new CornerRadius(0, 20, 20, 0);
        DockPanel.SetDock(Brand, stacked ? Dock.Top : Dock.Left);
        Toolbar.HorizontalAlignment = stacked ? HorizontalAlignment.Left : HorizontalAlignment.Right;
        Grid.SetColumnSpan(VerdictPanel, stacked ? 2 : 1);
        Grid.SetRow(GatePanel, stacked ? 1 : 0);
        Grid.SetColumn(GatePanel, stacked ? 0 : 1);
        Grid.SetColumnSpan(GatePanel, stacked ? 2 : 1);
        GatePanel.Margin = stacked ? new Thickness(0, 8, 0, 0) : new Thickness(0);
        GatePanel.BorderThickness = stacked ? new Thickness(0, 1, 0, 0) : new Thickness(1, 0, 0, 0);
        GatePanel.Padding = stacked ? new Thickness(0, 6, 0, 0) : new Thickness(8, 0, 0, 0);
        Grid.SetColumnSpan(ResultsTabs, stacked ? 3 : 1);
        Splitter.Visibility = stacked ? Visibility.Collapsed : Visibility.Visible;
        EvidenceSpace.Height = new GridLength(stacked ? 350 * scale : 0);
        Grid.SetColumn(EvidencePanel, stacked ? 0 : 2);
        Grid.SetColumnSpan(EvidencePanel, stacked ? 3 : 1);
        Grid.SetRow(EvidencePanel, stacked ? 1 : 0);
        EvidencePanel.Margin = stacked ? new Thickness(0, 12, 0, 0) : new Thickness(0);
    }

    private void OnClosing(object? sender, CancelEventArgs e)
    {
        if (exporting) e.Cancel = true;
        else if (inspection is not null)
        {
            CancelInspection();
            e.Cancel = true;
        }
        else e.Cancel = !CanDiscard();
    }

    private bool CanDiscard() => !unsaved || MessageBox.Show(this,
        "현재 검사 보고서를 저장하지 않았습니다. 이 결과를 닫을까요?",
        "미저장 보고서", MessageBoxButton.YesNo, MessageBoxImage.Warning, MessageBoxResult.No) == MessageBoxResult.Yes;

    private void OnDragOver(object sender, DragEventArgs e)
    {
        e.Effects = !IsBusy && GetDroppedManifest(e) is not null ? DragDropEffects.Copy : DragDropEffects.None;
        e.Handled = true;
    }

    private async void OnDrop(object sender, DragEventArgs e)
    {
        e.Handled = true;
        if (!IsBusy && GetDroppedManifest(e) is { } path) await CheckManifest(path);
    }

    private static string? GetDroppedManifest(DragEventArgs e) =>
        e.Data.GetData(DataFormats.FileDrop, autoConvert: false) is string[] { Length: 1 } paths &&
        string.Equals(Path.GetExtension(paths[0]), ".json", StringComparison.OrdinalIgnoreCase) ? paths[0] : null;

    private async Task PickManifest()
    {
        if (IsBusy) return;
        var dialog = new OpenFileDialog { Title = "매니페스트 열기", Filter = "JSON 매니페스트 (*.json)|*.json" };
        if (dialog.ShowDialog(this) == true) await CheckManifest(dialog.FileName);
    }

    private RecheckSummary? BeginInspection(string path, ContractInput contract, bool recheck)
    {
        var prior = recheck && path == liveManifest && liveComparison is { } previous &&
            contract == previous.Contract ? previous.Summary : null;
        ClearResult();
        return prior;
    }

    private void CompleteInspection(string json, string path, int exitCode, ContractInput contract, RecheckSummary? prior)
    {
        ShowReport(json, path, isSaved: false, exitCode, contract);
        if (liveComparison is not { } current || prior is null) return;
        var changes = current.Summary.Compare(prior);
        ChangeSummary.Text = changes.Summary;
        ChangeGates.Text = changes.Gates;
        RuleChanges.ItemsSource = changes.Rows;
        ChangesTab.Visibility = Visibility.Visible;
        ChangesTab.IsSelected = true;
        if (changes.Rows.Length > 0) RuleChanges.SelectedIndex = 0;
        UpdateDetails();
    }

    private async Task CheckManifest(string path, bool recheck = false)
    {
        if (!CanDiscard()) return;
        var contract = SelectedContract();
        var prior = BeginInspection(path, contract, recheck);
        if (contract.Requested && !IsLocalFixedPath(path))
        {
            Status.Text = "로컬 고정 드라이브에서 매니페스트를 선택하세요.";
            return;
        }
        int generation = inspectionGeneration;
        using var cancel = new CancellationTokenSource(TimeSpan.FromSeconds(45));
        inspection = cancel;
        SetBusy(true);
        ValidationState.Text = "검사 중";
        Status.Text = "매니페스트 검사 중…";
        try
        {
            var check = await RunChecker(path, contract, cancel.Token);
            cancel.Token.ThrowIfCancellationRequested();
            if (generation == inspectionGeneration)
                CompleteInspection(check.Json, path, check.ExitCode, contract, prior);
        }
        catch (OperationCanceledException) { Status.Text = "검사가 중단됐습니다. 다시 검사하려면 매니페스트를 여세요."; }
        catch (Exception error) when (error is IOException or JsonException or InvalidDataException or Win32Exception or DecoderFallbackException)
        {
            Status.Text = "검사 결과를 불러오지 못했습니다. 압축을 모두 풀었는지 확인한 뒤 다시 여세요.";
        }
        finally
        {
            inspection = null;
            if (verdict is null) ValidationState.Text = "대기";
            SetBusy(false);
        }
    }

    private static Process StartChecker(params string[] arguments)
    {
        var start = new ProcessStartInfo(Path.Combine(AppContext.BaseDirectory, "python", "python.exe"))
        {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true,
            RedirectStandardError = true, StandardOutputEncoding = Utf8, WorkingDirectory = AppContext.BaseDirectory
        };
        foreach (string argument in new[] { "-I", "-B", "-X", "utf8", "-m", "insuredatagate" })
            start.ArgumentList.Add(argument);
        foreach (string argument in arguments) start.ArgumentList.Add(argument);
        return Process.Start(start) ?? throw new IOException("Could not start the checker.");
    }

    private static string[] CheckerArguments(string manifest, ContractInput contract, params string[] command)
    {
        var arguments = new List<string>(command);
        if (contract.Requested && command is ["check", ..]) arguments.Add("--pii-breakdown");
        if (contract.Path is not null) arguments.AddRange(["--contract", contract.Path]);
        if (contract.ExpectedSha256 is not null) arguments.AddRange(["--contract-sha256", contract.ExpectedSha256]);
        return [..arguments, "--", manifest];
    }

    private static bool IsLocalFixedPath(string path)
    {
        try
        {
            string? root = Path.GetPathRoot(path);
            return Path.IsPathFullyQualified(path) && root is { Length: 3 } && char.IsAsciiLetter(root[0]) &&
                root[1] == ':' && root[2] is '\\' or '/' && new DriveInfo(root).DriveType == DriveType.Fixed;
        }
        catch (Exception error) when (error is IOException or ArgumentException or UnauthorizedAccessException)
        {
            return false;
        }
    }

    private static async Task<CheckerResult> RunChecker(string manifest, ContractInput contract, CancellationToken token)
    {
        using var process = StartChecker(CheckerArguments(manifest, contract, "check", "--json"));
        try
        {
            var errors = process.StandardError.BaseStream.CopyToAsync(Stream.Null, token);
            var result = new StringBuilder();
            var buffer = new char[4096];
            int read;
            while ((read = await process.StandardOutput.ReadAsync(buffer.AsMemory(), token)) != 0)
            {
                if (result.Length + read > ReportLimit) throw new InvalidDataException("Report too large.");
                result.Append(buffer, 0, read);
            }
            await process.WaitForExitAsync(token);
            await errors;
            if (process.ExitCode is not (0 or 1)) throw new IOException("Checker failed.");
            return new CheckerResult(result.ToString(), process.ExitCode);
        }
        finally
        {
            if (!process.HasExited)
            {
                process.Kill();
                await process.WaitForExitAsync();
            }
        }
    }

    private void PickReport()
    {
        if (IsBusy) return;
        var dialog = new OpenFileDialog { Title = "저장 보고서 열기", Filter = "JSON 검사 보고서 (*.json)|*.json" };
        if (dialog.ShowDialog(this) != true || !CanDiscard()) return;
        ClearResult();
        try
        {
            using var stream = File.OpenRead(dialog.FileName);
            if (stream.Length > ReportLimit) throw new InvalidDataException("Report too large.");
            using var reader = new StreamReader(stream, Utf8, detectEncodingFromByteOrderMarks: false);
            ShowReport(reader.ReadToEnd(), dialog.FileName, isSaved: true);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or JsonException or InvalidDataException or DecoderFallbackException)
        {
            Status.Text = "보고서를 열 수 없습니다. InsureDataGate에서 저장한 JSON 검사 보고서를 선택하세요.";
        }
    }

    private void SaveReport()
    {
        if (IsBusy || reportJson is null || liveManifest is null) return;
        var dialog = new SaveFileDialog
        {
            Title = "검사 보고서 저장", Filter = "JSON 검사 보고서 (*.json)|*.json",
            AddExtension = true, DefaultExt = ".json", OverwritePrompt = false
        };
        if (dialog.ShowDialog(this) != true) return;
        if (v2Report && !IsLocalFixedPath(dialog.FileName))
        {
            Status.Text = "로컬 고정 드라이브에 보고서를 저장하세요.";
            return;
        }
        string temporary = Path.Combine(Path.GetDirectoryName(dialog.FileName)!, $".inspection-{Guid.NewGuid():N}.tmp");
        bool created = false;
        try
        {
            using (var stream = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                created = true;
                using var writer = new StreamWriter(stream, Utf8);
                writer.Write(reportJson);
            }
            File.Move(temporary, dialog.FileName, overwrite: false);
            created = false;
            unsaved = false;
            Status.Text = v2Report ? $"{ValidationState.Text} · 보고서 저장 완료" :
                $"{ValidationState.Text} · 보고서 저장 완료 · {Path.GetFileName(dialog.FileName)}";
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            Status.Text = "보고서를 저장하지 못했습니다. 기존 파일은 보존했습니다. 새 이름과 쓰기 가능한 폴더를 선택하세요.";
        }
        finally
        {
            if (created)
            {
                try { File.Delete(temporary); }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
            }
        }
    }

    private async void OnExport(object sender, RoutedEventArgs e)
    {
        if (IsBusy || liveExport is not { } current) return;
        var dialog = new SaveFileDialog
        {
            Title = "모델 입력 JSONL 저장", Filter = "모델 입력 (*.jsonl)|*.jsonl",
            AddExtension = true, DefaultExt = ".jsonl", OverwritePrompt = false
        };
        if (dialog.ShowDialog(this) != true) return;
        if (current.Contract.Requested && !IsLocalFixedPath(dialog.FileName))
        {
            InvalidateExport();
            Status.Text = "F5로 재검사한 뒤 로컬 고정 드라이브에 저장하세요.";
            return;
        }
        exporting = true;
        SetBusy(true);
        ExportState.Text = "재검사 중…";
        Status.Text = "파일을 다시 검사해 모델 입력을 내보내는 중입니다.";
        try
        {
            using var process = StartChecker(CheckerArguments(current.Manifest, current.Contract,
                "export-inputs", "--expected-manifest-sha256", current.ManifestSha256, "--output", dialog.FileName));
            await Task.WhenAll(process.StandardOutput.BaseStream.CopyToAsync(Stream.Null),
                process.StandardError.BaseStream.CopyToAsync(Stream.Null), process.WaitForExitAsync());
            switch (process.ExitCode)
            {
                case 0:
                    ExportState.Text = "저장 완료";
                    Status.Text = v2Report ? "모델 입력 저장 완료" : $"모델 입력 저장 완료 · {Path.GetFileName(dialog.FileName)}";
                    break;
                case 1:
                    InvalidateExport();
                    Status.Text = "현재 파일이 검사 당시와 다릅니다. F5로 다시 검사하세요.";
                    break;
                case 2:
                    if (v2Report) InvalidateExport();
                    else ExportState.Text = "다른 경로 필요";
                    Status.Text = v2Report ? "기존 파일은 보존했습니다. F5로 재검사한 뒤 새 경로를 선택하세요." :
                        "모델 입력을 저장하지 못했습니다. 기존 파일은 보존했습니다. 새 경로를 선택하세요.";
                    break;
                default:
                    throw new IOException("Export failed.");
            }
        }
        catch (Exception error) when (error is IOException or Win32Exception)
        {
            if (v2Report) InvalidateExport();
            else ExportState.Text = "저장 실패";
            Status.Text = "저장 결과를 확인하지 못했습니다. 경로를 확인하고 F5로 다시 검사하세요.";
        }
        finally
        {
            exporting = false;
            SetBusy(false);
        }
    }

    private void ClearResult()
    {
        inspectionGeneration++;
        ResetComparison();
        reportJson = null;
        verdict = null;
        snapshot = null;
        liveManifest = null;
        liveExport = null;
        captionIdentity = null;
        Title = Caption;
        unsaved = v2Report = false;
        SaveButton.IsEnabled = false;
        RecheckButton.IsEnabled = false;
        ExportButton.IsEnabled = false;
        findings = null;
        findingTotal = 0;
        FilesTab.Visibility = Visibility.Visible;
        if (PiiTab.IsSelected) IssuesTab.IsSelected = true;
        PiiTab.Visibility = Visibility.Collapsed;
        PiiKinds.ItemsSource = null;
        PiiOverview.Text = "";
        Files.ItemsSource = Issues.ItemsSource = null;
        FindingSearch.Text = "";
        GateFilter.SelectedIndex = SeverityFilter.SelectedIndex = 0;
        ReviewFilters.Visibility = Visibility.Collapsed;
        FindingSearch.IsEnabled = false;
        UpdateFindings();
        ValidationState.Text = "대기";
        HumanState.Text = "별도 확인";
        ExportState.Text = "검사 필요";
        Summary.Text = "";
        IntegrityState.Text = PiiState.Text = ContractState.Text = "대기";
        Welcome.Visibility = Visibility.Visible;
        ReviewArea.Visibility = Visibility.Collapsed;
        VerdictBand.Visibility = ExportBand.Visibility = NewInspectionButton.Visibility = Visibility.Collapsed;
        RecheckButton.Visibility = SaveButton.Visibility = Visibility.Collapsed;
        ArrangeWorkspace();
        Surface.ScrollToTop();
        Details.Text = EmptyDetails;
    }

    private void ShowReport(string json, string path, bool isSaved, int exitCode = -1, ContractInput? contract = null)
    {
        string version = ReportVersion(json);
        if (version == InspectionReportV2.SchemaVersion)
        {
            ShowV2Report(InspectionReportV2.Parse(json, live: !isSaved), path, isSaved, exitCode, contract);
            ActivateReview(isSaved ? null : path);
            return;
        }
        if (contract?.Requested == true) throw new InvalidDataException("Expected a v2 report.");
        var report = JsonSerializer.Deserialize<InspectionReport>(json, ReportOptions);
        if (report?.SchemaVersion != "insuredatagate.report.v1" || report.Status is not ("PASS" or "BLOCK") ||
            report.Issues is null || report.Files is null ||
            report.Issues.Any(issue => string.IsNullOrEmpty(issue?.Code) || string.IsNullOrEmpty(issue.Location) || string.IsNullOrEmpty(issue.Message)) ||
            report.Files.Any(file => string.IsNullOrEmpty(file?.Path) || string.IsNullOrEmpty(file.Sha256) || file.Bytes < 0))
            throw new InvalidDataException("Invalid report schema.");
        reportJson = json;
        verdict = report.Status;
        if (!isSaved && exitCode == 0 && verdict == "PASS" && report.ManifestSha256 is { } hash)
            liveExport = new ExportInput(path, hash, new ContractInput(null, null));
        unsaved = !isSaved;
        var origin = isSaved ? "저장 보고서" : "로컬 매니페스트";
        var title = Path.GetFileName(path);
        var identity = $"데이터셋 {report.DatasetId ?? "확인 불가"} · 버전 {report.Version ?? "확인 불가"}";
        captionIdentity = $"{CaptionPart(report.DatasetId, 28)} · 버전 {CaptionPart(report.Version, 16)}";
        Title = $"InsureDataGate — {(isSaved ? "보관된 " : "")}{verdict} · {captionIdentity}";
        Status.Text = $"{verdict} · 검사 항목 {report.Issues.Length:N0}개 · {(isSaved ? "저장 보고서 · 과거 결과" : "미저장")}";
        Summary.Text = $"{identity} · {title}";
        snapshot = $"{identity}\n{origin}  {title}\n\n매니페스트 SHA-256\n{report.ManifestSha256 ?? "확인 불가"}";
        ValidationState.Text = isSaved ? $"보관된 {verdict}" : verdict;
        IntegrityState.Text = verdict == "PASS" ? "PASS" : "BLOCK";
        PiiState.Text = ContractState.Text = "v1 제외";
        var reviewCount = report.Issues.Count(issue => issue.RequiresReview);
        HumanState.Text = reviewCount == 0 ? "별도 확인" : $"선언 확인 {reviewCount:N0}건";
        ExportState.Text = isSaved ? "매니페스트 필요" : verdict == "PASS" ? "재검사 후 가능" : "차단";
        ShowFindings(report.Issues);
        Files.ItemsSource = report.Files;
        ResultsTabs.SelectedIndex = findingTotal == 0 ? 1 : 0;
        var visible = ResultsTabs.SelectedIndex == 0 ? Issues : Files;
        if (visible.Items.Count > 0) visible.SelectedIndex = 0;
        UpdateDetails();
        ActivateReview(isSaved ? null : path);
    }

    private void ActivateReview(string? manifest)
    {
        liveManifest = manifest;
        Welcome.Visibility = Visibility.Collapsed;
        ReviewArea.Visibility = Visibility.Visible;
        VerdictBand.Visibility = ExportBand.Visibility = NewInspectionButton.Visibility = Visibility.Visible;
        RecheckButton.Visibility = SaveButton.Visibility =
            manifest is null ? Visibility.Collapsed : Visibility.Visible;
        if (manifest is null)
            ShowPriorVerdict("보관된 결과", "\uE81C");
        else
        {
            bool passed = verdict == "PASS";
            VerdictTitle.Text = passed ? "검사 통과" : "출고 보류";
            VerdictIcon.Text = passed ? "\uE73E" : "\uEA39";
            VerdictIcon.Foreground = (Brush)FindResource(passed ? "Teal" : "Blocked");
            VerdictChip.Background = new SolidColorBrush(passed ?
                Color.FromRgb(221, 248, 239) : Color.FromRgb(255, 232, 236));
        }
        ArrangeWorkspace();
        Surface.ScrollToTop();
        SetBusy(IsBusy);
    }

    private static string ReportVersion(string json)
    {
        using var document = JsonDocument.Parse(json, new JsonDocumentOptions { MaxDepth = 12 });
        string? version = null;
        if (document.RootElement.ValueKind != JsonValueKind.Object)
            throw new InvalidDataException("Invalid report schema.");
        foreach (var property in document.RootElement.EnumerateObject())
        {
            if (!property.NameEquals("schema_version")) continue;
            if (version is not null || property.Value.ValueKind != JsonValueKind.String)
                throw new InvalidDataException("Invalid report schema.");
            version = property.Value.GetString();
        }
        return version ?? throw new InvalidDataException("Invalid report schema.");
    }

    private void ShowV2Report(InspectionReportV2 report, string path, bool isSaved, int exitCode, ContractInput? contract)
    {
        if (!isSaved && exitCode != (report.Status == "PASS" ? 0 : 1))
            throw new InvalidDataException("Report verdict does not match the checker exit.");
        if (!isSaved && report.Status == "PASS")
        {
            if (contract is not { Path: not null } || !report.CanExport(exitCode, contract.ExpectedSha256) ||
                report.ManifestSha256 is not { } manifestSha256)
                throw new InvalidDataException("Report does not match the active contract.");
            liveExport = new ExportInput(path, manifestSha256, contract);
        }

        v2Report = true;
        if (!isSaved && contract is { Path: not null, ExpectedSha256: { } pin } &&
            contract == SelectedContract() && InspectionReportV2.IsHash(pin) &&
            RecheckSummary.Capture(report) is { } summary)
            liveComparison = (contract, summary);
        reportJson = report.ToArchiveJson();
        verdict = report.Status;
        unsaved = !isSaved;
        captionIdentity = "v2 검사";
        Title = $"InsureDataGate — {(isSaved ? "보관된 " : "")}{verdict} · {captionIdentity}";
        int total = report.Events.Count + report.OmittedEvents;
        int Occurrences(string severity) => report.Counts
            .Where(pair => InspectionReportV2.Severity(pair.Key) == severity).Sum(pair => pair.Value);
        Status.Text = $"차단 {Occurrences("FAIL"):N0}건   ·   주의 {Occurrences("WARN"):N0}건   ·   정보 {Occurrences("INFO"):N0}건   ·   {(isSaved ? "읽기 전용" : "미저장")}";
        IntegrityState.Text = Gate("integrity");
        PiiState.Text = Gate("pii");
        ContractState.Text = Gate("contract");
        Summary.Text = $"전체 {total:N0}건 · 위치 {report.Events.Count:N0}건 표시 · 위치 생략 {report.OmittedEvents:N0}건";
        var tallies = PiiTally.FromReport(report);
        if (tallies.Length > 0)
        {
            int observations = tallies.Sum(row => row.Count);
            int omitted = tallies.Sum(row => row.Omitted);
            string coverage = report.Checks["pii"].CoverageComplete ? "" : "검사 미완료 · ";
            PiiOverview.Text = $"{coverage}개인정보 패턴 {observations:N0}건   ·   위치 생략 {omitted:N0}건";
            PiiKinds.ItemsSource = tallies;
            PiiKinds.SelectedIndex = 0;
            PiiTab.Visibility = Visibility.Visible;
            Summary.Text += $" · 개인정보 패턴 {observations:N0}건";
        }
        else if (report.PiiCounts is null)
            Summary.Text += " · 유형 집계 없음";
        snapshot = null;
        ValidationState.Text = isSaved ? $"보관된 {verdict}" : verdict;
        HumanState.Text = "별도 확인";
        ExportState.Text = isSaved ? "매니페스트 필요" : liveExport is null ? "차단" : "재검사 후 가능";
        ResultsTabs.SelectedIndex = 0;
        FilesTab.Visibility = Visibility.Collapsed;
        ReviewFilters.Visibility = Visibility.Visible;
        ShowFindings(ReviewItem.FromReport(report, tallies));
        if (Issues.Items.Count > 0) Issues.SelectedIndex = 0;
        UpdateDetails();

        string Gate(string name)
        {
            var check = report.Checks[name];
            return check.CoverageComplete || check.Status == "NOT_RUN" ? check.Status : $"{check.Status} (미완료)";
        }
    }

    private void ShowFindings(ReviewItem[] issues)
    {
        findingTotal = issues.Sum(issue => issue.Occurrences);
        findings = CollectionViewSource.GetDefaultView(issues);
        findings.Filter = item => item is ReviewItem issue && issue.Matches(FindingSearch.Text.Trim(),
            GateFilter.SelectedValue as string ?? "", SeverityFilter.SelectedValue as string ?? "");
        Issues.ItemsSource = findings;
        FindingSearch.IsEnabled = findingTotal > 0;
        UpdateFindings();
    }

    private void OnResetFilters(object sender, RoutedEventArgs e)
    {
        GateFilter.SelectedIndex = SeverityFilter.SelectedIndex = 0;
        FindingSearch.Clear();
        if (Issues.Items.Count > 0)
        {
            Issues.SelectedIndex = 0;
            Issues.ScrollIntoView(Issues.SelectedItem);
        }
    }

    private void OnSearch(object sender, RoutedEventArgs e)
    {
        if (findings is null) return;
        var selected = Issues.SelectedItem;
        findings.Refresh();
        if (selected is not null && Issues.Items.Contains(selected)) Issues.SelectedItem = selected;
        else if (Issues.Items.Count > 0) Issues.SelectedIndex = 0;
        if (Issues.SelectedItem is { } current) Issues.ScrollIntoView(current);
        UpdateFindings();
        UpdateDetails();
    }

    private void UpdateFindings()
    {
        int shown = Issues.Items.Cast<ReviewItem>().Sum(issue => issue.Occurrences);
        FindingCount.Text = $"{shown:N0} / {findingTotal:N0}건";
        NoFindings.Visibility = shown == 0 ? Visibility.Visible : Visibility.Collapsed;
        NoFindings.Text = reportJson is null ? "검사 결과가 여기에 표시됩니다."
            : findingTotal == 0 ? "보고된 항목이 없습니다." : "일치하는 항목이 없습니다. 검색어나 필터를 확인하세요.";
    }

    private void OnSelection(object sender, SelectionChangedEventArgs e) => UpdateDetails();

    private void ResetComparison()
    {
        liveComparison = null;
        if (ChangesTab.IsSelected) IssuesTab.IsSelected = true;
        ChangesTab.Visibility = Visibility.Collapsed;
        RuleChanges.ItemsSource = null;
        ChangeSummary.Text = ChangeGates.Text = "";
    }

    private void OnOpenCurrentRule(object sender, RoutedEventArgs e) => OpenEvidence();

    private string? EvidenceQuery()
    {
        if (PiiTab.IsSelected && PiiKinds.SelectedItem is PiiTally { Retained: > 0 } kind)
            return $"{kind.Code} {kind.PiiKind}";
        if (!ChangesTab.IsSelected || RuleChanges.SelectedItem is not RuleChange { After: > 0 } current) return null;
        if (current.PiiKind is null) return current.Code;
        return PiiKinds.Items.Cast<PiiTally>().Any(row => row.Code == current.Code &&
            row.PiiKind == current.PiiKind && row.Retained > 0) ? $"{current.Code} {current.PiiKind}" : null;
    }

    private void OpenEvidence()
    {
        if (EvidenceQuery() is not { } query) return;
        IssuesTab.IsSelected = true;
        GateFilter.SelectedIndex = SeverityFilter.SelectedIndex = 0;
        FindingSearch.Text = query;
        if (Issues.Items.Count > 0) Issues.SelectedIndex = 0;
        Issues.Focus();
    }

    private void UpdateDetails()
    {
        if (Details is null) return;
        var selected = v2Report && IssuesTab.IsSelected ? Issues?.SelectedItem as ReviewItem : null;
        UpdateChart(selected?.Rates);
        bool comparing = ChangesTab.IsSelected;
        bool byKind = PiiTab.IsSelected;
        EvidenceHeading.Text = comparing ? "직전 검사와 비교" : byKind ? "유형별 근거와 조치" : "검사 근거와 조치";
        if (selected is not null) EvidenceHeading.Text = selected.RuleName;
        OpenCurrentRule.Visibility = comparing || byKind ? Visibility.Visible : Visibility.Collapsed;
        OpenCurrentRule.IsEnabled = EvidenceQuery() is not null;
        OpenCurrentRule.Content = byKind ? "기록된 위치 보기" : "현재 검사 항목에서 보기";
        if (byKind)
        {
            Details.Text = PiiKinds.SelectedItem is PiiTally tally ? tally.Evidence() : EmptyDetails;
            Details.ScrollToHome();
            return;
        }
        if (comparing)
        {
            const string scope = "같은 매니페스트와 계약의 전체 건수를 비교합니다. 개별 행의 변경 여부는 추적하지 않습니다.";
            string reason = RuleChanges.SelectedItem is RuleChange change ? change.Evidence() : "비교할 규칙이 없습니다.";
            Details.Text = $"{reason}\n\n{scope}\n\n이 비교는 보고서에 저장되지 않습니다.";
            Details.ScrollToHome();
            return;
        }
        var evidence = ResultsTabs.SelectedIndex == 0 && Issues?.SelectedItem is ReviewItem issue
            ? v2Report ? issue.Evidence() : $"입력 위치  {issue.Location}\n규칙  {issue.Code} · {issue.Kind}\n\n{issue.Message}"
            : ResultsTabs.SelectedIndex == 1 && Files?.SelectedItem is CheckedFile file
                ? $"파일  {file.Path}\n크기  {file.Bytes:N0} 바이트\n\n파일 SHA-256\n{file.Sha256}"
                : v2Report && findingTotal == 0 ? "보고된 위반이 없습니다. 출처 사용 권리와 정답 정확성은 별도로 검토하세요." : EmptyDetails;
        Details.Text = snapshot is null ? evidence : $"{evidence}\n\n검사 시점의 스냅샷\n{snapshot}";
        Details.ScrollToHome();
    }

    private bool IsBusy => inspection is not null || exporting;

    private void UpdateChart(InspectionReportV2.NullMetrics? rates)
    {
        RateChart.Visibility = rates is null ? Visibility.Collapsed : Visibility.Visible;
        if (rates is null)
        {
            BaselineRate.Value = CandidateRate.Value = 0;
            BaselinePct.Text = CandidatePct.Text = RateDelta.Text = "";
            return;
        }
        double before = 100d * rates.BaselineNulls / rates.BaselineRows;
        double after = 100d * rates.CandidateNulls / rates.CandidateRows;
        BaselineRate.Value = before;
        CandidateRate.Value = after;
        BaselinePct.Text = $"{before:F2}%";
        CandidatePct.Text = $"{after:F2}%";
        double delta = after - before;
        RateDelta.Text = delta < 0.005 ? "+0.01%p 미만" : $"+{delta:F2}%p";
    }

    private static string CaptionPart(string? value, int limit)
    {
        if (string.IsNullOrWhiteSpace(value)) return "확인 불가";
        var text = new StringInfo(string.Concat(value.Select(ch => char.IsControl(ch) ? ' ' : ch)));
        return text.LengthInTextElements <= limit ? text.String : text.SubstringByTextElements(0, limit) + "…";
    }

    private void SetBusy(bool busy)
    {
        NewInspectionButton.IsEnabled = OpenManifestButton.IsEnabled = OpenReportButton.IsEnabled = !busy;
        ContractButton.IsEnabled = ContractShaInput.IsEnabled = !busy;
        ClearContractButton.IsEnabled = !busy && SelectedContract().Requested;
        ClearContractButton.Visibility = SelectedContract().Requested ? Visibility.Visible : Visibility.Collapsed;
        RecheckButton.IsEnabled = !busy && liveManifest is not null;
        SaveButton.IsEnabled = !busy && reportJson is not null && liveManifest is not null;
        ExportButton.IsEnabled = !busy && liveExport is not null;
        CancelButton.IsEnabled = inspection is not null;
        CancelButton.Visibility = inspection is not null ? Visibility.Visible : Visibility.Collapsed;
    }

    private void ShowPriorVerdict(string heading, string glyph)
    {
        VerdictTitle.Text = heading;
        VerdictIcon.Text = glyph;
        VerdictIcon.Foreground = (Brush)FindResource("Muted");
        VerdictChip.Background = (Brush)FindResource("Line");
    }

    private void InvalidateExport()
    {
        ResetComparison();
        liveExport = null;
        ExportButton.IsEnabled = false;
        ValidationState.Text = $"이전 {verdict}";
        ShowPriorVerdict("재검사 필요", "\uE72C");
        ExportState.Text = "재검사 필요";
        Title = $"InsureDataGate — 재검사 필요 · {captionIdentity}";
    }

    private sealed record ContractInput(string? Path, string? ExpectedSha256)
    {
        public bool Requested => Path is not null || ExpectedSha256 is not null;
    }

    private sealed record CheckerResult(string Json, int ExitCode);
    private sealed record ExportInput(string Manifest, string ManifestSha256, ContractInput Contract);

    private sealed record InspectionReport(string SchemaVersion, string Status, string? DatasetId,
        string? Version, string? ManifestSha256, ReviewItem[] Issues, CheckedFile[] Files);
    private sealed record CheckedFile(string Path, string Sha256, long Bytes);
}
