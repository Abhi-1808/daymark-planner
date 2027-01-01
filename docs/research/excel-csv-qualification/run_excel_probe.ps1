<#
Isolated Microsoft Excel COM qualification script for Daymark CSV exports.
By default, writes all new Excel re-saved CSVs and JSON results into a NEW
timestamped directory under %TEMP%\daymark-excel-qual-runs\<timestamp>\ so
historical committed evidence under outputs\ and results\ is never overwritten.
#>
param(
    [string]$FixturesDir = (Join-Path $PSScriptRoot "fixtures"),
    [string]$RunDir      = (Join-Path ([System.IO.Path]::GetTempPath()) ("daymark-excel-qual-runs\" + (Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmssZ"))),
    [string]$ResultsDir  = "",
    [string]$WorkDir     = ""
)

$ErrorActionPreference = "Stop"
if (-not $ResultsDir) { $ResultsDir = Join-Path $RunDir "results" }
if (-not $WorkDir)    { $WorkDir    = Join-Path $RunDir "outputs" }
New-Item -ItemType Directory -Force -Path $ResultsDir | Out-Null
New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
$gitSha = (& git -C (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")) rev-parse HEAD 2>$null)
if (-not $gitSha) { $gitSha = "unknown" }

function Get-SheetDump($ws, [string[]]$Columns) {
    $ur = $ws.UsedRange
    $rows = $ur.Rows.Count
    $cols = $ur.Columns.Count
    $headers = @()
    for ($c = 1; $c -le $cols; $c++) {
        $headers += [string]$ur.Cells.Item(1, $c).Text
    }
    $idxMap = @{}
    foreach ($colName in $Columns) {
        $pos = [array]::IndexOf($headers, $colName)
        if ($pos -ge 0) { $idxMap[$colName] = $pos + 1 }
    }
    $records = @()
    for ($r = 2; $r -le $rows; $r++) {
        $obj = [ordered]@{ excel_row = $r }
        foreach ($colName in $Columns) {
            if ($idxMap.ContainsKey($colName)) {
                $cell = $ur.Cells.Item($r, $idxMap[$colName])
                $val2 = $cell.Value2
                $obj[$colName] = [ordered]@{
                    value2        = $val2
                    value2_type   = if ($null -eq $val2) { "null" } else { $val2.GetType().FullName }
                    text          = [string]$cell.Text
                    formula       = [string]$cell.Formula
                    has_formula   = [bool]$cell.HasFormula
                    number_format = [string]$cell.NumberFormat
                }
            }
        }
        $records += $obj
    }
    return [ordered]@{
        row_count = $rows
        col_count = $cols
        headers   = $headers
        records   = $records
    }
}

function Invoke-QueryTableImport($excel, [string]$InputPath, [int]$ColCount, [int]$ColumnDataType, [string]$OutCsvPath, [string[]]$Cols) {
    $txtCopy = Join-Path $WorkDir ([System.IO.Path]::GetFileNameWithoutExtension($InputPath) + ".txt")
    Copy-Item $InputPath $txtCopy -Force
    $wb = $excel.Workbooks.Add()
    try {
        $ws = $wb.Worksheets.Item(1)
        $qt = $ws.QueryTables.Add("TEXT;$txtCopy", $ws.Range("A1"))
        $qt.TextFilePlatform             = 65001 # UTF-8
        $qt.TextFileStartRow             = 1
        $qt.TextFileParseType            = 1     # xlDelimited
        $qt.TextFileTextQualifier        = 1     # xlTextQualifierDoubleQuote
        $qt.TextFileCommaDelimiter       = $true
        $qt.TextFileTabDelimiter         = $false
        $qt.TextFileSemicolonDelimiter   = $false
        $qt.TextFileSpaceDelimiter       = $false
        $qt.TextFileConsecutiveDelimiter = $false
        $qt.TextFileColumnDataTypes      = [int[]](@($ColumnDataType) * $ColCount)
        $qt.AdjustColumnWidth            = $false

        $config = [ordered]@{
            connection_type                = "TEXT"
            assigned_text_file_platform    = 65001
            readback_text_file_platform    = [int]$qt.TextFilePlatform
            text_file_start_row            = [int]$qt.TextFileStartRow
            text_file_parse_type       = [int]$qt.TextFileParseType
            text_file_text_qualifier   = [int]$qt.TextFileTextQualifier
            text_file_comma            = [bool]$qt.TextFileCommaDelimiter
            text_file_tab              = [bool]$qt.TextFileTabDelimiter
            text_file_semicolon        = [bool]$qt.TextFileSemicolonDelimiter
            text_file_space            = [bool]$qt.TextFileSpaceDelimiter
            text_file_consecutive      = [bool]$qt.TextFileConsecutiveDelimiter
            text_file_other            = [bool]$qt.TextFileOtherDelimiter
            text_file_other_char       = [string]$qt.TextFileOtherChar
            text_file_trailing_minus   = [bool]$qt.TextFileTrailingMinusNumbers
            column_data_type_code      = $ColumnDataType
            column_data_type_label     = if ($ColumnDataType -eq 2) { "xlTextFormat" } else { "xlGeneralFormat" }
            column_count               = $ColCount
            background_query_property  = [bool]$qt.BackgroundQuery
            refresh_call_arg           = "Refresh(false) — synchronous"
            adjust_column_width        = [bool]$qt.AdjustColumnWidth
        }

        [void]$qt.Refresh($false)
        $qt.Delete()

        $dump = Get-SheetDump $ws $Cols
        if ($OutCsvPath) {
            if (Test-Path $OutCsvPath) { Remove-Item $OutCsvPath -Force }
            $wb.SaveAs($OutCsvPath, 62) # xlCSVUTF8
        }
        return [ordered]@{
            query_table_config = $config
            sheet              = $dump
        }
    } finally {
        $wb.Close($false)
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($wb)
    }
}

$fullCols = @("course", "title", "notes", "start", "end", "due", "done", "busy", "skip_days", "completed_days", "modified")
$uniCols  = @("kind", "course", "title", "notes", "start", "end", "due", "done", "busy")
$mlCols   = @("kind", "title", "notes")

$results = [ordered]@{
    probe_daymark_sha  = $gitSha.Trim()
    run_timestamp_utc  = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    excel_version      = $null
    excel_build        = $null
    os              = (Get-CimInstance Win32_OperatingSystem).Caption + " " + (Get-CimInstance Win32_OperatingSystem).BuildNumber
    culture         = (Get-Culture).Name
    ui_culture      = (Get-UICulture).Name
    automation_note = "Invisible Excel COM instance with AutomationSecurity=3 (msoAutomationSecurityForceDisable), DisplayAlerts=false, EnableEvents=false, AskToUpdateLinks=false. Interactive Power Query UI (Data > From Text/CSV) and interactive formula-bar editing were not tested."
    countercheck_1_unicode_only = [ordered]@{}
    countercheck_2_minimal_multiline = [ordered]@{}
    full_12_record_scenarios = [ordered]@{}
}

$existingPids = @(Get-Process -Name EXCEL -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)
$excel = $null
try {
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $excel.AskToUpdateLinks = $false
    $excel.EnableEvents = $false
    $excel.AutomationSecurity = 3

    $results.excel_version = $excel.Version
    $results.excel_build   = $excel.Build

    # --- Countercheck 1: Unicode-only task CSV (no dates, no multiline) ---
    Write-Host "[CC1] Unicode-only direct open (no BOM)..."
    $uniNoBom = Join-Path $FixturesDir "daymark-unicode-only.csv"
    $uniBom   = Join-Path $FixturesDir "daymark-unicode-only-bom.csv"
    $wb = $excel.Workbooks.Open($uniNoBom)
    try {
        $results.countercheck_1_unicode_only["direct_open_no_bom"] = Get-SheetDump $wb.Worksheets.Item(1) $uniCols
        $p1 = Join-Path $WorkDir "resaved_uni_only_direct_utf8.csv"
        $p2 = Join-Path $WorkDir "resaved_uni_only_direct_ansi.csv"
        if (Test-Path $p1) { Remove-Item $p1 -Force }
        if (Test-Path $p2) { Remove-Item $p2 -Force }
        $wb.SaveAs($p1, 62) # xlCSVUTF8
        $wb.SaveAs($p2, 6)  # xlCSV
    } finally {
        $wb.Close($false)
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($wb)
    }

    Write-Host "[CC1] Unicode-only direct open (with BOM)..."
    $wb = $excel.Workbooks.Open($uniBom)
    try {
        $results.countercheck_1_unicode_only["direct_open_with_bom"] = Get-SheetDump $wb.Worksheets.Item(1) $uniCols
        $p3 = Join-Path $WorkDir "resaved_uni_only_bom_utf8.csv"
        if (Test-Path $p3) { Remove-Item $p3 -Force }
        $wb.SaveAs($p3, 62) # xlCSVUTF8
    } finally {
        $wb.Close($false)
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($wb)
    }

    # --- Countercheck 2: Minimal quoted multiline CSVs (LF and CRLF) ---
    foreach ($variant in @("lf", "crlf")) {
        $mlPath = Join-Path $FixturesDir "daymark-minimal-multiline-$variant.csv"
        Write-Host "[CC2] Minimal multiline ($variant) direct open..."
        $wb = $excel.Workbooks.Open($mlPath)
        try {
            $results.countercheck_2_minimal_multiline["${variant}_direct_open"] = Get-SheetDump $wb.Worksheets.Item(1) $mlCols
        } finally {
            $wb.Close($false)
            [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($wb)
        }
        Write-Host "[CC2] Minimal multiline ($variant) QueryTable UTF-8 Text..."
        $results.countercheck_2_minimal_multiline["${variant}_querytable_utf8_text"] = Invoke-QueryTableImport $excel $mlPath 3 2 $null $mlCols
    }

    # --- Full 12-record fixture scenarios ---
    $fullNoBom = Join-Path $FixturesDir "daymark-full-export.csv"
    $fullBom   = Join-Path $FixturesDir "daymark-full-export-bom.csv"

    Write-Host "[FULL] Direct open (no BOM)..."
    $wb = $excel.Workbooks.Open($fullNoBom)
    try {
        $results.full_12_record_scenarios["direct_open_no_bom"] = Get-SheetDump $wb.Worksheets.Item(1) $fullCols
        $pf1 = Join-Path $WorkDir "resaved_full_direct_utf8.csv"
        $pf2 = Join-Path $WorkDir "resaved_full_direct_ansi.csv"
        if (Test-Path $pf1) { Remove-Item $pf1 -Force }
        if (Test-Path $pf2) { Remove-Item $pf2 -Force }
        $wb.SaveAs($pf1, 62)
        $wb.SaveAs($pf2, 6)
    } finally {
        $wb.Close($false)
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($wb)
    }

    Write-Host "[FULL] Reopen resaved_full_direct_utf8.csv..."
    $wb = $excel.Workbooks.Open((Join-Path $WorkDir "resaved_full_direct_utf8.csv"))
    try {
        $results.full_12_record_scenarios["reopen_resaved_direct_utf8"] = Get-SheetDump $wb.Worksheets.Item(1) $fullCols
    } finally {
        $wb.Close($false)
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($wb)
    }

    Write-Host "[FULL] QueryTable UTF-8 General..."
    $colCount = $results.full_12_record_scenarios["direct_open_no_bom"].col_count
    $results.full_12_record_scenarios["querytable_utf8_general"] = Invoke-QueryTableImport $excel $fullNoBom $colCount 1 (Join-Path $WorkDir "resaved_full_qt_general.csv") $fullCols

    Write-Host "[FULL] QueryTable UTF-8 All Text..."
    $results.full_12_record_scenarios["querytable_utf8_all_text"] = Invoke-QueryTableImport $excel $fullNoBom $colCount 2 (Join-Path $WorkDir "resaved_full_qt_all_text.csv") $fullCols

    Write-Host "[FULL] Reopen resaved_full_qt_all_text.csv..."
    $wb = $excel.Workbooks.Open((Join-Path $WorkDir "resaved_full_qt_all_text.csv"))
    try {
        $results.full_12_record_scenarios["reopen_resaved_qt_all_text"] = Get-SheetDump $wb.Worksheets.Item(1) $fullCols
    } finally {
        $wb.Close($false)
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($wb)
    }

    Write-Host "[FULL] Direct open (with BOM)..."
    $wb = $excel.Workbooks.Open($fullBom)
    try {
        $results.full_12_record_scenarios["direct_open_with_bom"] = Get-SheetDump $wb.Worksheets.Item(1) $fullCols
    } finally {
        $wb.Close($false)
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($wb)
    }

    $jsonPath = Join-Path $ResultsDir "excel-probe-results.json"
    [System.IO.File]::WriteAllText($jsonPath, ($results | ConvertTo-Json -Depth 12 -Compress), (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "Wrote $jsonPath"
} finally {
    if ($null -ne $excel) {
        try { $excel.Quit() } catch {}
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($excel)
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    $afterPids = @(Get-Process -Name EXCEL -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)
    $strays = $afterPids | Where-Object { $_ -notin $existingPids }
    if ($strays) {
        Write-Host "Note: EXCEL PIDs still exiting: $($strays -join ', ')"
    } else {
        Write-Host "Excel COM exited cleanly (zero stray EXCEL processes)."
    }
}
