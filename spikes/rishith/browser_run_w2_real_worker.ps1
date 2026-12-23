param(
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$BaseUrl = "http://127.0.0.1:5173",
    [int]$Port = 9334,
    [string]$RepoInWsl = "~/JATAYU"
)
# Browser run on cases the REAL worker completed (W2-RS-05 / R-RS-04): scenarios A, B and C seeded as labelled TEST
# INPUT into a fresh store file, run by `saakshya.orchestrator.main` (prepare + serve), then served by the API in store
# mode (SAAKSHYA_SERVICES=store). Today no LoanProposal exists (Structuring is a stub until Week 3), so there is no
# review packet: the page must say the real missing item (the proposal, not the CAM), offer no Approve, and the server
# must refuse an APPROVE sent anyway. Synthetic data only. The officer1 dev password is read from the API container log
# at run time and is never written anywhere.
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
$noPacketLine = "No review packet yet: this run has no loan proposal, so there is nothing to approve."

# The server's answers for one case, sent from this browser through the UI proxy with a separate officer1 session:
# GET /review (the named reason) and an APPROVE with the case's current version (the screen offers no Approve).
function Get-ServerAnswers([string]$caseId, [string]$key) {
    $probe = @"
(async () => {
  const j = (r) => r.json().catch(() => ({}));
  const login = await fetch('/api/v1/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: 'officer1', password: '$pw' }) });
  const token = (await j(login)).access_token;
  const auth = { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' };
  const review = await fetch('/api/v1/cases/$caseId/review', { headers: auth });
  const rv = await j(review);
  const c = await j(await fetch('/api/v1/cases/$caseId', { headers: auth }));
  const zero = '0'.repeat(64);
  const d = await fetch('/api/v1/cases/$caseId/decision', { method: 'POST',
    headers: { ...auth, 'Idempotency-Key': '$key' },
    body: JSON.stringify({ kind: 'APPROVE', case_version: c.case_version, run_no: 1,
      proposal_hash: zero, cam_hash: zero, reason_text: '' }) });
  const dv = await j(d);
  return JSON.stringify({ review_status: review.status, review_code: rv.error && rv.error.code,
    review_details: rv.error && rv.error.details, approve_status: d.status, approve_code: dv.error && dv.error.code,
    approve_details: dv.error && dv.error.details });
})()
"@
    return (Invoke-Js $probe)
}

try {
    Invoke-Cdp "Page.enable" | Out-Null
    Invoke-Cdp "Emulation.setDeviceMetricsOverride" @{ width = 1280; height = 900; deviceScaleFactor = 1; mobile = $false } | Out-Null
    $ver = Invoke-RestMethod "http://127.0.0.1:$Port/json/version"
    Write-Log "Real-worker browser run, $((Get-Date).ToUniversalTime().ToString('yyyy-MM-dd HH:mm')) UTC, $($ver.Browser) (headless), UI $BaseUrl, API in store mode on cases the real worker completed (synthetic)"

    Write-Log "1 sign in as officer1"
    Invoke-Cdp "Page.navigate" @{ url = "$BaseUrl/login" } | Out-Null
    Wait-Js "document.querySelector('#username') && document.body.innerText.includes('SYNTHETIC')" "login page with the synthetic banner"
    Set-Field "#username" "officer1"
    Set-Field "#password" $pw
    Click-Button "Sign in"
    Wait-Js "[...document.querySelectorAll('a')].some(x => x.textContent.trim() === 'CASE-RW-A')" "case list with CASE-RW-A, B and C"
    Assert-Js "['CASE-RW-B','CASE-RW-C'].every(id => [...document.querySelectorAll('a')].some(x => x.textContent.trim() === id))" "CASE-RW-B and CASE-RW-C listed"
    Save-Shot "RW-00-case-list"

    foreach ($name in @("A", "B", "C")) {
        $caseId = "CASE-RW-$name"
        Write-Log "${name}: no review packet, no Approve, APPROVE refused by the server"
        Invoke-Js "(() => { const a = [...document.querySelectorAll('a')].find(x => x.textContent.trim() === '$caseId'); a.click(); return true; })()" | Out-Null
        Wait-Js "$(Text-Has $caseId) && $(Text-Has $noPacketLine)" "${name}: page says '$noPacketLine'"
        Assert-Js "document.body.innerText.includes('SYNTHETIC')" "${name}: synthetic banner on screen"
        Assert-Js "!document.querySelector('#decision-title')" "${name}: no decision panel"
        Assert-Js "!$($findButton.Replace('LABEL', "'Approve for sanction'"))" "${name}: no Approve for sanction button"
        Assert-Js "!document.body.innerText.includes('no CAM')" "${name}: the page does not say the CAM is missing"
        Save-Shot "RW-$name-no-packet"
        $answers = Get-ServerAnswers $caseId "w2-real-worker-browser-run-$name-approve-1"
        Write-Log "  server: $answers"
        $a = $json.DeserializeObject($answers)
        if ($a["review_status"] -ne 409 -or $a["review_code"] -ne "E-API-008" -or $a["review_details"]["missing"] -ne "LOAN_PROPOSAL") {
            throw "${name}: expected GET /review 409 E-API-008 with missing LOAN_PROPOSAL"
        }
        Write-Log "  ok   ${name}: GET /review 409 E-API-008, reason $($a['review_details']['reason']), missing $($a['review_details']['missing'])"
        if ($a["approve_status"] -lt 400) { throw "${name}: APPROVE was accepted ($($a['approve_status']))" }
        Write-Log "  ok   ${name}: APPROVE refused: HTTP $($a['approve_status']) $($a['approve_code'])"
        Invoke-Js "history.back(); true" | Out-Null
        Wait-Js "[...document.querySelectorAll('a')].some(x => x.textContent.trim() === 'CASE-RW-A')" "case list shown again"
    }
    Write-Log "RESULT: A, B and C passed (no packet, reason line names the proposal, no Approve, APPROVE refused)"

    # CASE-RW-N is scenario A seeded without the applicant bank statement: the real Intake names it missing (#131) and
    # the graph stops the run at NEEDS_DOCS (#146). The page's own words are logged, not assumed.
    if (Invoke-Js "[...document.querySelectorAll('a')].some(x => x.textContent.trim() === 'CASE-RW-N')") {
        Write-Log "N: no applicant bank statement, the case stops at NEEDS_DOCS"
        Invoke-Js "(() => { const a = [...document.querySelectorAll('a')].find(x => x.textContent.trim() === 'CASE-RW-N'); a.click(); return true; })()" | Out-Null
        Wait-Js "document.querySelector('#case-title') && document.querySelector('#case-title').innerText.includes('CASE-RW-N') && document.querySelector('#case-title').innerText.includes('Needs documents')" "N: status shown as 'Needs documents'"
        Assert-Js "document.body.innerText.includes('SYNTHETIC')" "N: synthetic banner on screen"
        Assert-Js "!document.querySelector('#decision-title')" "N: no decision panel"
        Assert-Js "!$($findButton.Replace('LABEL', "'Approve for sanction'"))" "N: no Approve for sanction button"
        if (Invoke-Js "!!document.querySelector('[role=tab]')") { Click-Tab "History" }
        Assert-Js "!document.querySelector('.timeline').innerText.includes('Awaiting approval')" "N: the status history never reaches Awaiting approval"
        Write-Log ("  page says: " + (Invoke-Js "(document.body.innerText.match(/No review packet yet[^\n]*/) || ['(no such line)'])[0]"))
        Write-Log ("  page names the missing bank statement: " + (Invoke-Js "/bank statement/i.test(document.body.innerText)"))
        Save-Shot "RW-N-needs-docs"
        $answers = Get-ServerAnswers "CASE-RW-N" "w2-real-worker-browser-run-N-approve-1"
        Write-Log "  server: $answers"
        $a = $json.DeserializeObject($answers)
        if ($a["review_status"] -ne 409) { throw "N: expected GET /review 409, got $($a['review_status'])" }
        if ($a["approve_status"] -lt 400) { throw "N: APPROVE was accepted ($($a['approve_status']))" }
        Write-Log "  ok   N: GET /review $($a['review_status']) $($a['review_code']); APPROVE refused: HTTP $($a['approve_status']) $($a['approve_code'])"
        Write-Log "RESULT: NEEDS_DOCS case passed (Needs documents, never Awaiting approval, no Approve, APPROVE refused)"
    } else {
        Write-Log "NOTE: CASE-RW-N is not seeded, the NEEDS_DOCS case was not run"
    }
}
finally {
    try { $ws.Dispose() } catch {}
    try { Stop-Process -Id $proc.Id -Force } catch {}
    Start-Sleep -Milliseconds 500
    Remove-Item -Recurse -Force $profileDir -ErrorAction SilentlyContinue
}
