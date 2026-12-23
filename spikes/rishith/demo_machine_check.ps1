param(
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$RepoInWsl = "~/JATAYU",
    [switch]$AnyCommit
)
# The browser check on the demo machine, one command, about two minutes. Run it from Windows PowerShell:
#   powershell -ExecutionPolicy Bypass -File spikes\rishith\demo_machine_check.ps1 -OutDir C:\demo-check
# It refuses to run unless the checkout has the same files as the `integration` tip (-AnyCommit is only for testing this script). It seeds a
# new database, starts the API and the UI, runs the four browser scripts, reads the store, and stops what it started.
# Needs Docker Desktop, the built images and Chrome. Synthetic data only. summary.txt holds the date, the commit and the
# result of each part; no password is written anywhere.
$ErrorActionPreference = "Continue"
New-Item -ItemType Directory -Force $OutDir | Out-Null
$summary = Join-Path $OutDir "summary.txt"
function Write-Line([string]$line) { Add-Content -Path $summary -Value $line -Encoding utf8; Write-Output $line }
Set-Content -Path $summary -Value "Demo machine check, $((Get-Date).ToUniversalTime().ToString('yyyy-MM-dd HH:mm')) UTC" -Encoding utf8
$env:UPLOAD_RUN_PDF_PASSWORD = [guid]::NewGuid().ToString()   # for one synthetic file of this run, kept in memory only
$env:ANY_COMMIT = $(if ($AnyCommit) { "1" } else { "0" })
$env:WSLENV = "UPLOAD_RUN_PDF_PASSWORD:ANY_COMMIT"
function Invoke-Side([string]$step) { wsl.exe -d Ubuntu -- bash -lc "cd $RepoInWsl && bash spikes/rishith/demo_machine_check.sh $step" }

$failed = 0
try {
    $started = @(Invoke-Side "start")
    $values = @{}
    foreach ($line in $started) { if ($line -match '^(COMMIT|TIP|CASE|FILES)=(.+)$') { $values[$Matches[1]] = $Matches[2].Trim() } }
    if (-not $values["CASE"]) { Write-Line "FAIL start: $($started | Select-Object -Last 1)"; $failed = 1; exit 1 }
    $where = $(if ($AnyCommit) { "-AnyCommit: a test of this script only, NOT the demo check" } else { "same files as the integration tip, no changed files" })
    Write-Line "commit $($values['COMMIT']) ($where)"
    $parts = @(
        @{ name = "seeded-note"; script = "browser_run_w3_seeded_note.ps1"; extra = @() },
        @{ name = "real-worker"; script = "browser_run_w3_real_worker.ps1"; extra = @() },
        @{ name = "interrupted"; script = "browser_run_w3_real_worker.ps1"; extra = @("-Interrupted") },
        @{ name = "upload-api"; script = "browser_run_w3_upload_api.ps1"; extra = @("-CaseId", $values["CASE"], "-FilesDir", $values["FILES"]) }
    )
    foreach ($part in $parts) {
        $dir = Join-Path $OutDir $part.name
        $scriptPath = Join-Path $PSScriptRoot $part.script
        $partArgs = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $scriptPath, "-OutDir", $dir, "-RepoInWsl", $RepoInWsl) + $part.extra
        & powershell.exe @partArgs | Out-Null
        $ok = $LASTEXITCODE -eq 0 -and (Select-String -Quiet -Path (Join-Path $dir "run_log.txt") -Pattern '^RESULT')
        Write-Line "$(if ($ok) { 'PASS' } else { 'FAIL' }) $($part.name)"
        if (-not $ok) { $failed++ }
    }
    Write-Line "store after the uploads:"
    foreach ($line in @(Invoke-Side "report")) { Write-Line "  $line" }
}
finally {
    Invoke-Side "stop" | Out-Null
    Write-Line "RESULT: $(if ($failed -eq 0) { 'every part passed' } else { "$failed part(s) failed; see the run_log.txt of each" })"
}
exit $failed
