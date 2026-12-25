param(
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$BaseUrl = "http://127.0.0.1:5173",
    [int]$Port = 9334,
    [string]$RepoInWsl = "~/JATAYU",
    [switch]$Interrupted
)
# Browser run on cases the REAL worker completed, Week 3 (Structuring writes a proposal, generator 0.7.0). Seed first with
# `spikes/rishith/seed_real_worker_cases.py seed`, then serve the file with the API in store mode (SETUP section 7b).
# A and C: three LOW same-party findings in the memo, no open objection, Approve works. B: refused with E-DEC-002.
# N: Needs documents. With -Interrupted only CASE-RW-I is run (needs the "Run the analysis again" button on the page).
# Synthetic data only. The officer1 dev password is read from the API container log and is never written anywhere.
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Web.Extensions
$json = New-Object System.Web.Script.Serialization.JavaScriptSerializer
$json.MaxJsonLength = [int]::MaxValue
New-Item -ItemType Directory -Force $OutDir | Out-Null
$log = Join-Path $OutDir "run_log.txt"
Set-Content -Path $log -Value "" -Encoding utf8
function Write-Log([string]$line) { Add-Content -Path $log -Value $line -Encoding utf8; Write-Output $line }

$ErrorActionPreference = "Continue"
$pw = (wsl -d Ubuntu -- bash -lc "cd $RepoInWsl && bash spikes/rishith/browser_run_dev_password.sh" | Where-Object { $_ -match '^\S{8,}$' } | Select-Object -Last 1)
$ErrorActionPreference = "Stop"
if (-not $pw) { throw "could not read the officer1 dev password from the API container log" }

$chrome = "C:\Program Files\Google\Chrome\Application\chrome.exe"
$profileDir = Join-Path $OutDir "chrome-profile"
$chromeArgs = @("--headless=new", "--remote-debugging-port=$Port", "--user-data-dir=`"$profileDir`"", "--window-size=1280,900",
    "--no-first-run", "--no-default-browser-check", "--hide-scrollbars", "about:blank")
$proc = Start-Process $chrome -ArgumentList $chromeArgs -PassThru
$list = $null
for ($i = 0; $i -lt 60 -and -not $list; $i++) {
    try { $list = Invoke-RestMethod "http://127.0.0.1:$Port/json/list" } catch { Start-Sleep -Milliseconds 250 }
}
$page = @($list | Where-Object { $_.type -eq "page" })[0]
$ws = New-Object System.Net.WebSockets.ClientWebSocket
$ct = [Threading.CancellationToken]::None
$ws.ConnectAsync([Uri]$page.webSocketDebuggerUrl, $ct).Wait()
$script:msgId = 0

function Invoke-Cdp([string]$method, [hashtable]$params = @{}) {
    $script:msgId++
    $want = $script:msgId
    $bytes = [Text.Encoding]::UTF8.GetBytes($json.Serialize(@{ id = $want; method = $method; params = $params }))
    $ws.SendAsync((New-Object 'ArraySegment[byte]' (, $bytes)), [Net.WebSockets.WebSocketMessageType]::Text, $true, $ct).Wait()
    $buf = New-Object byte[] 1048576
    while ($true) {
        $ms = New-Object IO.MemoryStream
        do {
            $r = $ws.ReceiveAsync((New-Object 'ArraySegment[byte]' (, $buf)), $ct).GetAwaiter().GetResult()
            $ms.Write($buf, 0, $r.Count)
        } while (-not $r.EndOfMessage)
        $obj = $json.DeserializeObject([Text.Encoding]::UTF8.GetString($ms.ToArray()))
        if ($obj.ContainsKey("id") -and $obj["id"] -eq $want) {
            if ($obj.ContainsKey("error")) { throw "CDP $method failed: $($json.Serialize($obj['error']))" }
            return $obj["result"]
        }
    }
}

function Invoke-Js([string]$expr) {
    $r = Invoke-Cdp "Runtime.evaluate" @{ expression = $expr; returnByValue = $true; awaitPromise = $true }
    if ($r.ContainsKey("exceptionDetails")) { throw "JS failed: $($json.Serialize($r['exceptionDetails']))" }
    return $r["result"]["value"]
}

function Save-Shot([string]$name) {
    $h = [int](Invoke-Js "Math.ceil(document.documentElement.scrollHeight)")
    Invoke-Cdp "Emulation.setDeviceMetricsOverride" @{ width = 1280; height = [Math]::Max($h, 600); deviceScaleFactor = 1; mobile = $false } | Out-Null
    Start-Sleep -Milliseconds 200
    $r = Invoke-Cdp "Page.captureScreenshot" @{ format = "png" }
    [IO.File]::WriteAllBytes((Join-Path $OutDir "$name.png"), [Convert]::FromBase64String($r["data"]))
    Write-Log "  shot $name.png"
}

function Wait-Js([string]$cond, [string]$what, [int]$timeoutMs = 15000) {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while ($sw.ElapsedMilliseconds -lt $timeoutMs) {
        if (Invoke-Js "!!($cond)") { Write-Log "  ok   $what ($($sw.ElapsedMilliseconds) ms)"; return }
        Start-Sleep -Milliseconds 150
    }
    Write-Log ("  page: " + (Invoke-Js "document.body.innerText.replace(/\s+/g,' ').slice(0, 1500)"))
    Save-Shot "FAILED-$($what -replace '[^A-Za-z0-9]+','-')"
    throw "timeout waiting for: $what"
}

function Assert-Js([string]$cond, [string]$what) {
    if (Invoke-Js "!!($cond)") { Write-Log "  ok   $what" } else {
        Write-Log "  FAIL $what"
        Write-Log ("  page: " + (Invoke-Js "document.body.innerText.replace(/\s+/g,' ').slice(0, 1500)"))
        Save-Shot "FAILED-$($what -replace '[^A-Za-z0-9]+','-')"
        throw "check failed: $what"
    }
}

function Set-Field([string]$selector, [string]$text) {
    Invoke-Js "(() => { const el = document.querySelector('$selector'); el.focus(); el.select(); return true; })()" | Out-Null
    Invoke-Cdp "Input.insertText" @{ text = $text } | Out-Null
}

$findButton = "[...document.querySelectorAll('button')].find(b => b.textContent.trim() === LABEL)"
function Click-Button([string]$label) {
    $res = Invoke-Js "(() => { const b = $($findButton.Replace('LABEL', "'$label'")); if (!b) return 'missing'; if (b.disabled) return 'disabled'; b.click(); return 'clicked'; })()"
    Write-Log "  click '$label': $res"
    if ($res -ne "clicked") { throw "could not click '$label': $res" }
}
# The case page shows one tab at a time (UI guide v2 page 15): open a tab before reading its text.
function Click-Tab([string]$label) {
    $res = Invoke-Js "(() => { const t = [...document.querySelectorAll('[role=tab]')].find(x => x.textContent.trim().split(' ')[0] === '$label'); if (!t) return 'missing'; t.click(); return 'clicked'; })()"
    Write-Log "  tab '$label': $res"
    if ($res -ne "clicked") { throw "could not open tab '$label': $res" }
}
function Text-Has([string]$s) { return "document.body.innerText.includes('$s')" }
function Open-Case([string]$caseId, [string]$ready) {
    Invoke-Js "(() => { const a = [...document.querySelectorAll('a')].find(x => x.textContent.trim() === '$caseId'); a.click(); return true; })()" | Out-Null
    Wait-Js "document.querySelector('#case-title') && document.querySelector('#case-title').innerText.includes('$caseId') && ($ready)" "$caseId open"
    Assert-Js "document.body.innerText.includes('SYNTHETIC')" "${caseId}: synthetic banner on screen"
    Assert-Js "!/\{[A-Z_]+\}/.test(document.body.innerText)" "${caseId}: no raw {PLACEHOLDER} on screen"
}
function Back-ToList {
    Invoke-Js "history.back(); true" | Out-Null
    Wait-Js "[...document.querySelectorAll('a')].some(x => x.textContent.trim() === 'CASE-RW-A')" "case list shown again"
}
function Test-Approve { return [bool](Invoke-Js "(() => { const b = $($findButton.Replace('LABEL', "'Approve for sanction'")); return !!b && !b.disabled; })()") }
$noApprove = "!$($findButton.Replace('LABEL', "'Approve for sanction'"))"

try {
    Invoke-Cdp "Page.enable" | Out-Null
    Invoke-Cdp "Emulation.setDeviceMetricsOverride" @{ width = 1280; height = 900; deviceScaleFactor = 1; mobile = $false } | Out-Null
    $ver = Invoke-RestMethod "http://127.0.0.1:$Port/json/version"
    Write-Log "Week 3 real-worker browser run, $((Get-Date).ToUniversalTime().ToString('yyyy-MM-dd HH:mm')) UTC, $($ver.Browser) (headless), UI $BaseUrl, API in store mode; seeded synthetic test input, not uploaded"
    Write-Log "1 sign in as officer1"
    Invoke-Cdp "Page.navigate" @{ url = "$BaseUrl/login" } | Out-Null
    Wait-Js "document.querySelector('#username') && document.body.innerText.includes('SYNTHETIC')" "login page with the synthetic banner"
    Set-Field "#username" "officer1"
    Set-Field "#password" $pw
    Click-Button "Sign in"
    Wait-Js "['A','B','C','N','I'].every(n => [...document.querySelectorAll('a')].some(x => x.textContent.trim() === 'CASE-RW-' + n))" "case list with CASE-RW-A, B, C, N and I"
    Save-Shot "RW-00-case-list"

    if ($Interrupted) {
        Write-Log "I: the worker went silent, the case is INTERRUPTED"
        Open-Case "CASE-RW-I" "document.querySelector('.chip-interrupted')"
        Assert-Js "document.querySelector('#case-title').innerText.includes('Interrupted')" "I: status shown as 'Interrupted'"
        Assert-Js "getComputedStyle(document.querySelector('.chip-interrupted')).borderStyle === 'dashed'" "I: the Interrupted chip has its own style"
        Assert-Js "$(Text-Has 'stopped before it finished')" "I: the page says the analysis stopped"
        Assert-Js "!document.querySelector('#decision-title')" "I: no decision panel"
        Assert-Js $noApprove "I: no Approve for sanction button"
        Save-Shot "RW-I-interrupted"
        Click-Button "Run the analysis again"
        Wait-Js "$(Text-Has 'Run 2 is queued for analysis.') && document.querySelector('#case-title').innerText.includes('Queued for analysis')" "I: run 2 queued by the server"
        Assert-Js "!$($findButton.Replace('LABEL', "'Run the analysis again'"))" "I: the button is gone while the run is queued (shown only when a run can start again)"
        Save-Shot "RW-I-run-again"
        Write-Log "RESULT: interrupted case passed (own style, no Approve, run 2 queued through the API)"
        return
    }

    foreach ($name in @("A", "C")) {
        Write-Log "${name}: three LOW same-party findings in the memo, no open objection, Approve works"
        Open-Case "CASE-RW-$name" "document.querySelector('#decision-title')"
        Click-Tab "Memo"
        $n = Invoke-Js "[...document.querySelectorAll('ul.list li')].filter(li => li.innerText.includes('POSSIBLE_SAME_PARTY')).length"
        Write-Log "  memo sentences naming POSSIBLE_SAME_PARTY: $n"
        if ($n -ne 3) { throw "${name}: expected 3 POSSIBLE_SAME_PARTY sentences, got $n" }
        Assert-Js "!/no fraud signals/i.test(document.body.innerText)" "${name}: the memo does not say 'no fraud signals'"
        Assert-Js "$(Text-Has 'No open blocking objections.')" "${name}: no open objection"
        if (-not (Test-Approve)) { throw "${name}: Approve is not enabled" }
        Write-Log "  ok   ${name}: Approve for sanction is enabled"
        Save-Shot "RW-$name-review"
        Click-Button "Approve for sanction"
        Wait-Js "$(Text-Has 'Decision recorded')" "${name}: decision recorded"
        Save-Shot "RW-$name-approved"
        Back-ToList
    }

    Write-Log "B: hard fraud rule, no Approve on screen, the server refuses with E-DEC-002"
    Open-Case "CASE-RW-B" "document.querySelector('#decision-title')"
    Assert-Js $noApprove "B: no Approve for sanction button"
    Assert-Js "$(Text-Has 'POL-FRD-001')" "B: the failed hard rule POL-FRD-001 is named"
    Write-Log ("  banner says: " + (Invoke-Js "(document.querySelector('.banner-detail') || {textContent: '(no such line)'}).textContent"))
    Save-Shot "RW-B-blocked"
    $probe = @"
(async () => {
  const j = (r) => r.json().catch(() => ({}));
  const login = await fetch('/api/v1/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: 'officer1', password: '$pw' }) });
  const auth = { Authorization: 'Bearer ' + (await j(login)).access_token, 'Content-Type': 'application/json' };
  const p = await j(await fetch('/api/v1/cases/CASE-RW-B/review', { headers: auth }));
  const r = await fetch('/api/v1/cases/CASE-RW-B/decision', { method: 'POST',
    headers: { ...auth, 'Idempotency-Key': 'w3-real-worker-browser-run-b-approve-1' },
    body: JSON.stringify({ kind: 'APPROVE', case_version: p.case_version, run_no: p.run_no,
      proposal_hash: p.proposal_hash, cam_hash: p.cam_hash, reason_text: '' }) });
  const d = await j(r);
  return 'HTTP ' + r.status + ' ' + (d.error && d.error.code);
})()
"@
    $answer = Invoke-Js $probe
    Write-Log "  B approve sent from the same browser with the packet's own hashes: $answer"
    if ($answer -ne "HTTP 409 E-DEC-002") { throw "B: expected HTTP 409 E-DEC-002" }
    Back-ToList

    Write-Log "N: no applicant bank statement, the case stops at NEEDS_DOCS"
    Open-Case "CASE-RW-N" "document.querySelector('#case-title').innerText.includes('Needs documents')"
    Assert-Js "!document.querySelector('#decision-title')" "N: no decision panel"
    Assert-Js $noApprove "N: no Approve for sanction button"
    Save-Shot "RW-N-needs-docs"
    Write-Log "RESULT: A and C approved, B refused (E-DEC-002), N stopped at Needs documents"
}
finally {
    try { $ws.Dispose() } catch {}
    try { Stop-Process -Id $proc.Id -Force } catch {}
    Start-Sleep -Milliseconds 500
    Remove-Item -Recurse -Force $profileDir -ErrorAction SilentlyContinue
}
