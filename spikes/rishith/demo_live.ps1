param(
    [string]$RepoInWsl = "~/JATAYU",
    [string]$FilesDir = (Join-Path ([Environment]::GetFolderPath("MyDocuments")) "Saakshya demo files 2"),
    [string]$WorkerCommand = "",
    [switch]$Stop
)
# The live demo, one command. Run it from Windows PowerShell:
#   powershell -ExecutionPolicy Bypass -File spikes\rishith\demo_live.ps1            (start)
#   powershell -ExecutionPolicy Bypass -File spikes\rishith\demo_live.ps1 -Stop      (stop)
# Start: a new database with three seeded cases (approvable, fraud, missing statement), then the API (store mode), the web app and the REAL worker, which
# keeps running so a case uploaded during the demo is analysed. When all three are ready it prints the address, the
# sign-in passwords (on this terminal only, never into a file) and what to type for the New case step, and copies one
# set of clean synthetic PDFs to -FilesDir. Stop: stops only the worker, the API and the web app that start started.
# The worker is `python -m saakshya.orchestrator.main`; -WorkerCommand replaces it only for a test. Needs Docker Desktop and the
# built images. Synthetic data only.
$ErrorActionPreference = "Continue"
function Invoke-Side([string]$step) { wsl.exe -d Ubuntu -- bash -lc "cd $RepoInWsl && bash spikes/rishith/demo_live.sh $step" }

if ($Stop) {
    Invoke-Side "stop"
    exit 0
}

if ($WorkerCommand) {
    $env:DEMO_WORKER_CMD = $WorkerCommand
    $env:WSLENV = "DEMO_WORKER_CMD"
}
$sw = [Diagnostics.Stopwatch]::StartNew()
$lines = @(Invoke-Side "up")  # up: check, start (or keep a demo that already runs), check again
$ready = $null
$files = $null
foreach ($line in $lines) {
    if ($line -match '^READY=(.+)$') { $ready = $Matches[1].Trim() }
    elseif ($line -match '^FILES=(.+)$') { $files = $Matches[1].Trim() }
    else { Write-Output $line }
}
if (-not $ready) {
    Write-Output "The live demo did not start. Run this script with -Stop to stop whatever did start."
    exit 1
}

New-Item -ItemType Directory -Force $FilesDir | Out-Null
Copy-Item -Path (Join-Path $files "*.pdf") -Destination $FilesDir -Force
Write-Output ""
Write-Output "PDFs for the New case step: $FilesDir"
Write-Output ""
Write-Output "Ready after $([int]$sw.Elapsed.TotalSeconds) s. Open $ready"
Write-Output "Sign-in passwords (DEV ONLY, shown here only, new for every start; do not save them):"
# Straight to the console: never through a variable, a pipeline to a file or a log.
Invoke-Side "passwords" | Out-Host
Write-Output "Share only the Chrome window, never the whole screen. Sign in before sharing; turn off save-password pop-ups."
Write-Output "Stop it with: powershell -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Stop"
exit 0
