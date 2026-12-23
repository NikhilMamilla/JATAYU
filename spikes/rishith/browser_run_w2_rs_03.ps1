param(
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$BaseUrl = "http://127.0.0.1:5173",
    [int]$Port = 9333,
    [string]$RepoInWsl = "~/JATAYU"
)
# W2-RS-03 browser run: drives a real headless Chrome over the DevTools protocol through the decision screen for the
# three DEV ONLY demo cases A, B and C, saving a screenshot per step and a log of every check. Synthetic data only.
# Needs: the dev stack of docs/setup/SETUP.md section 7 freshly started (demo data), Chrome at the default path, WSL Ubuntu.
# Run from Windows PowerShell:  powershell -File browser_run_w2_rs_03.ps1 -OutDir <empty folder>
# The officer1 dev password is read from the API container log at run time; it is never written anywhere.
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

function Wait-Js([string]$cond, [string]$what, [int]$timeoutMs = 15000) {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while ($sw.ElapsedMilliseconds -lt $timeoutMs) {
        if (Invoke-Js "!!($cond)") { Write-Log "  ok   $what ($($sw.ElapsedMilliseconds) ms)"; return }
        Start-Sleep -Milliseconds 150
    }
    Save-Shot "FAILED-$($what -replace '[^A-Za-z0-9]+','-')"
    throw "timeout waiting for: $what"
}

function Assert-Js([string]$cond, [string]$what) {
    if (Invoke-Js "!!($cond)") { Write-Log "  ok   $what" } else {
        Write-Log "  FAIL $what"
        Write-Log ("  panel: " + (Invoke-Js "(() => { const s = document.querySelector('#decision-title'); return s ? s.closest('section').innerText.replace(/\s+/g,' ') : document.body.innerText.slice(0, 1500); })()"))
        Save-Shot "FAILED-$($what -replace '[^A-Za-z0-9]+','-')"
        throw "check failed: $what"
    }
}

function Save-Shot([string]$name) {
    $h = [int](Invoke-Js "Math.ceil(document.documentElement.scrollHeight)")
    Invoke-Cdp "Emulation.setDeviceMetricsOverride" @{ width = 1280; height = [Math]::Max($h, 600); deviceScaleFactor = 1; mobile = $false } | Out-Null
    Start-Sleep -Milliseconds 200
    $r = Invoke-Cdp "Page.captureScreenshot" @{ format = "png" }
    [IO.File]::WriteAllBytes((Join-Path $OutDir "$name.png"), [Convert]::FromBase64String($r["data"]))
    Write-Log "  shot $name.png"
}

function Set-Field([string]$selector, [string]$text) {
    Invoke-Js "(() => { const el = document.querySelector('$selector'); el.focus(); el.select(); return true; })()" | Out-Null
    Invoke-Cdp "Input.insertText" @{ text = $text } | Out-Null
}

# Buttons are found by their visible text (what the officer reads), never by test ids.
$findButton = "[...document.querySelectorAll('button')].find(b => b.textContent.trim() === LABEL)"
function Test-ButtonEnabled([string]$label) { return [bool](Invoke-Js "(() => { const b = $($findButton.Replace('LABEL', "'$label'")); return !!b && !b.disabled; })()") }
function Click-Button([string]$label) {
    $res = Invoke-Js "(() => { const b = $($findButton.Replace('LABEL', "'$label'")); if (!b) return 'missing'; if (b.disabled) return 'disabled'; b.click(); return 'clicked'; })()"
    Write-Log "  click '$label': $res"
    if ($res -ne "clicked") { throw "could not click '$label': $res" }
}
# Presses a DISABLED button through React's own props from DevTools (an officer cannot do this): proves the server
# refuses even if the screen were bypassed.
function Force-Button([string]$label) {
    $res = Invoke-Js "(() => { const b = $($findButton.Replace('LABEL', "'$label'")); if (!b) return 'missing'; const k = Object.keys(b).find(x => x.startsWith('__reactProps')); b[k].onClick(); return b.disabled ? 'forced (button was disabled)' : 'forced (button was enabled)'; })()"
    Write-Log "  force '$label' through React props from DevTools: $res"
}
# The case page shows one tab at a time (UI guide v2 page 15): open a tab before reading its text.
function Click-Tab([string]$label) {
    $res = Invoke-Js "(() => { const t = [...document.querySelectorAll('[role=tab]')].find(x => x.textContent.trim().split(' ')[0] === '$label'); if (!t) return 'missing'; t.click(); return 'clicked'; })()"
    Write-Log "  tab '$label': $res"
    if ($res -ne "clicked") { throw "could not open tab '$label': $res" }
}
function Text-Has([string]$s) { return "document.body.innerText.includes('$s')" }
function Open-Case([string]$caseId) {
    Invoke-Js "(() => { const a = [...document.querySelectorAll('a')].find(x => x.textContent.trim() === '$caseId'); a.click(); return true; })()" | Out-Null
    Wait-Js "document.querySelector('#decision-title') && document.body.innerText.includes('$caseId')" "case $caseId open with the decision panel"
}
function Back-ToList {
    Invoke-Js "history.back(); true" | Out-Null
    Wait-Js "[...document.querySelectorAll('a')].some(x => x.textContent.trim() === 'CASE-A001')" "case list shown again"
}

try {
    Invoke-Cdp "Page.enable" | Out-Null
    Invoke-Cdp "Emulation.setDeviceMetricsOverride" @{ width = 1280; height = 900; deviceScaleFactor = 1; mobile = $false } | Out-Null
    $ver = Invoke-RestMethod "http://127.0.0.1:$Port/json/version"
    Write-Log "W2-RS-03 browser run, $((Get-Date).ToUniversalTime().ToString('yyyy-MM-dd HH:mm')) UTC, $($ver.Browser) (headless), UI $BaseUrl, API DEV ONLY demo data (synthetic)"

    Write-Log "1 sign in as officer1"
    Invoke-Cdp "Page.navigate" @{ url = "$BaseUrl/login" } | Out-Null
    Wait-Js "document.querySelector('#username') && document.body.innerText.includes('SYNTHETIC')" "login page with the synthetic banner"
    Wait-Js "document.body.innerText.includes('API: reachable')" "footer says API: reachable"
    Set-Field "#username" "officer1"
    Save-Shot "01-login"
    Set-Field "#password" $pw
    Click-Button "Sign in"
    Wait-Js "[...document.querySelectorAll('a')].some(x => x.textContent.trim() === 'CASE-A001')" "case list with CASE-A001"
    Save-Shot "02-case-list"

    Write-Log "A: approve works"
    Open-Case "CASE-A001"
    Assert-Js "document.body.innerText.includes('Approve for sanction')" "wording 'Approve for sanction' on screen"
    if (-not (Test-ButtonEnabled "Approve for sanction")) { throw "A: Approve is disabled" }
    Write-Log "  ok   A: Approve for sanction is enabled"
    Save-Shot "A1-review"
    Click-Button "Approve for sanction"
    Wait-Js "$(Text-Has 'Decision recorded')" "A: decision recorded"
    Save-Shot "A2-approved"
    Write-Log ("  text " + (Invoke-Js "document.querySelector('.ok') ? document.querySelector('.ok').innerText.replace(/\s+/g,' ') : ''"))
    Back-ToList

    Write-Log "B: approve refused (E-DEC-002), reject works"
    Open-Case "CASE-B001"
    Assert-Js "!$($findButton.Replace('LABEL', "'Approve for sanction'"))" "B: no Approve for sanction button (a HARD policy rule failed)"
    Assert-Js "$(Text-Has 'Approval is not possible: hard policy rule(s) POL-FRD-001 failed')" "B: hard-rule text shown"
    Click-Tab "Objections"
    Assert-Js "$(Text-Has 'Can only lead to reject or send back.')" "B: HARD objection says it can only lead to reject or send back"
    Save-Shot "B1-blocked"
    # The screen offers no Approve, so the server's own refusal is shown by sending the approve request from this same
    # browser through the UI proxy, with the binding values the screen shows (a separate officer1 session).
    $probe = @"
(async () => {
  const j = (r) => r.json().catch(() => ({}));
  const login = await fetch('/api/v1/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: 'officer1', password: '$pw' }) });
  const token = (await j(login)).access_token;
  const auth = { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' };
  const p = await j(await fetch('/api/v1/cases/CASE-B001/review', { headers: auth }));
  const r = await fetch('/api/v1/cases/CASE-B001/decision', { method: 'POST',
    headers: { ...auth, 'Idempotency-Key': 'w2-rs-03-browser-run-b-approve-1' },
    body: JSON.stringify({ kind: 'APPROVE', case_version: p.case_version, run_no: p.run_no,
      proposal_hash: p.proposal_hash, cam_hash: p.cam_hash, reason_text: '' }) });
  const text = await r.text();
  return 'HTTP ' + r.status + ' ' + text.replace(/"request_id":"[^"]*"/, '"request_id":"..."').slice(0, 300);
})()
"@
    $answer = Invoke-Js $probe
    Write-Log "  B approve sent from the same browser through the UI proxy: $answer"
    if ($answer -notmatch '^HTTP 409 .*E-DEC-002') { throw "B: expected HTTP 409 E-DEC-002" }
    Write-Log "  ok   B: server refused APPROVE with 409 E-DEC-002"
    Assert-Js "$(Text-Has 'Approval is not possible')" "B: screen unchanged after the refused request"
    if (Test-ButtonEnabled "Reject") { throw "B: Reject must be disabled without a reason" }
    Write-Log "  ok   B: Reject disabled without a reason"
    Set-Field "#decision-reason" "Circular trading between related parties; cannot lend on this file."
    Click-Button "Reject"
    Wait-Js "$(Text-Has 'Decision recorded')" "B: reject recorded"
    Save-Shot "B3-rejected"
    Write-Log ("  text " + (Invoke-Js "document.querySelector('.ok') ? document.querySelector('.ok').innerText.replace(/\s+/g,' ') : ''"))
    Back-ToList

    Write-Log "C: answer, stale refusal (E-DEC-001), missing reason (E-DEC-007), success"
    Open-Case "CASE-C001"
    Click-Tab "Objections"
    Save-Shot "C1-open-objection"
    $answerId = Invoke-Js "(() => { const t = document.querySelector('textarea[id^=answer-]'); return t ? t.id : ''; })()"
    if (-not $answerId) { throw "C: no answerable objection" }
    Set-Field "[id=`"$answerId`"]" "Checked the hidden text: it is an instruction inside a document, not evidence; ignored."
    Click-Button "Answer objection"
    Wait-Js "!document.querySelector('textarea[id^=answer-]')" "C: answer accepted (the answer box is gone)"
    Write-Log ("  answer shown on screen: " + (Invoke-Js "document.body.innerText.includes('Checked the hidden text')"))
    Save-Shot "C2-answered"
    Click-Button "Approve for sanction"
    Wait-Js "$(Text-Has 'E-DEC-001')" "C: stale screen refused with E-DEC-001"
    Wait-Js "$(Text-Has 'The case changed after you opened it')" "C: packet reloaded, changes listed"
    Assert-Js "[...document.querySelectorAll('p')].some(p => p.innerText.trim().endsWith('version 5'))" "C: the page header line ends with the reloaded 'version 5'"
    Save-Shot "C3-stale-refused-E-DEC-001"
    Write-Log ("  text " + (Invoke-Js "document.querySelector('[role=alert]') ? document.querySelector('[role=alert]').innerText.replace(/\s+/g,' ') : ''"))
    $reviewed = Invoke-Js "(() => { const b = [...document.querySelectorAll('button')].find(x => x.textContent.startsWith('I have reviewed version')); return b ? b.textContent.trim() : ''; })()"
    Click-Button $reviewed
    Click-Button "Approve for sanction"
    Wait-Js "$(Text-Has 'E-DEC-007')" "C: approve without a reason refused with E-DEC-007"
    Save-Shot "C4-reason-required-E-DEC-007"
    Set-Field "#decision-reason" "Objection answered: the hidden instruction was ignored; the file supports the proposal."
    Click-Button "Approve for sanction"
    Wait-Js "$(Text-Has 'Decision recorded')" "C: approve with a reason recorded"
    Save-Shot "C5-approved"
    Write-Log ("  text " + (Invoke-Js "document.querySelector('.ok') ? document.querySelector('.ok').innerText.replace(/\s+/g,' ') : ''"))
    Write-Log "RESULT: all three flows passed"
}
finally {
    try { $ws.Dispose() } catch {}
    try { Stop-Process -Id $proc.Id -Force } catch {}
    Start-Sleep -Milliseconds 500
    Remove-Item -Recurse -Force $profileDir -ErrorAction SilentlyContinue
}
