param(
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$BaseUrl = "http://127.0.0.1:5173",
    [int]$Port = 9334,
    [string]$RepoInWsl = "~/JATAYU"
)
# Browser run of the seeded-documents note (decision 63) and of the evidence viewer on a case the REAL worker completed.
# Seed first with `spikes/rishith/seed_real_worker_cases.py seed`, then serve that file with the API in store mode (SETUP
# section 7b). Synthetic data only. The officer1 dev password is read from the API container log and is never written.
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
# Memo sentences show either one button.evidence per id (old screen) or one "6 sources" chip, .sourcechip, that lists
# its ids as button.evidence (new screen). Works with both: when no matching button.evidence is visible, click each
# visible .sourcechip in turn until one is (a chip with one id opens the viewer at once). $want is a JS test on an
# element's textContent, for example "t => t.includes(':T:')". Returns the evidence id that was opened.
function Open-Evidence([string]$want, [string]$what) {
    $vis = "[...document.querySelectorAll('#panel-memo button.evidence'), ...document.querySelectorAll('button.evidence')].filter(b => b.getClientRects().length > 0 && ($want)(b.textContent.trim()))"
    $click = "(() => { const b = $vis[0]; if (!b) return ''; b.click(); return b.textContent.trim(); })()"
    $ev = Invoke-Js $click
    if (-not $ev) {
        $n = [int](Invoke-Js "[...document.querySelectorAll('.sourcechip')].filter(s => s.getClientRects().length > 0).length")
        for ($i = 0; $i -lt $n -and -not $ev; $i++) {
            Invoke-Js "(() => { [...document.querySelectorAll('.sourcechip')].filter(s => s.getClientRects().length > 0)[$i].click(); return true; })()" | Out-Null
            Start-Sleep -Milliseconds 300
            Write-Log "  click source chip $($i + 1) of $n ($what)" | Out-Host
            $ev = Invoke-Js $click
            if (-not $ev) {
                # a chip with one id opens the viewer directly
                $ev = Invoke-Js "(() => { const c = document.querySelector('aside[aria-label=""Evidence viewer""] h2 code'); const t = c ? c.textContent.trim() : ''; return t && ($want)(t) ? t : ''; })()"
            }
        }
    }
    if (-not $ev) { throw "no evidence chip for: $what" }
    Write-Log "  click chip $ev ($what)" | Out-Host # a function returns all its output: keep the log line out of it
    return $ev
}
function Text-Has([string]$s) { return "document.body.innerText.includes('$s')" }
$seeded = "seeded synthetic test data, not uploaded files"
try {
    Invoke-Cdp "Page.enable" | Out-Null
    Invoke-Cdp "Emulation.setDeviceMetricsOverride" @{ width = 1280; height = 900; deviceScaleFactor = 1; mobile = $false } | Out-Null
    $ver = Invoke-RestMethod "http://127.0.0.1:$Port/json/version"
    Write-Log "Seeded-documents note and evidence viewer, $((Get-Date).ToUniversalTime().ToString('yyyy-MM-dd HH:mm')) UTC, $($ver.Browser) (headless), UI $BaseUrl, API in store mode; seeded synthetic test input, not uploaded"
    Invoke-Cdp "Page.navigate" @{ url = "$BaseUrl/login" } | Out-Null
    Wait-Js "document.querySelector('#username') && document.body.innerText.includes('SYNTHETIC')" "login page with the synthetic banner"
    Assert-Js "!$(Text-Has $seeded)" "no note on the sign-in page"
    Set-Field "#username" "officer1"
    Set-Field "#password" $pw
    Click-Button "Sign in"
    Wait-Js "[...document.querySelectorAll('a')].some(x => x.textContent.trim() === 'CASE-RW-A')" "case list with CASE-RW-A"
    Assert-Js "$(Text-Has $seeded)" "note on the case list"
    Save-Shot "SD-01-case-list"
    Invoke-Js "(() => { [...document.querySelectorAll('a')].find(x => x.textContent.trim() === 'CASE-RW-A').click(); return true; })()" | Out-Null
    Wait-Js "document.querySelectorAll('button.evidence, .sourcechip').length > 0" "CASE-RW-A open with evidence chips"
    Assert-Js "$(Text-Has $seeded)" "note on the case page"
    Click-Tab "Memo"
    $ev = Open-Evidence "t => t.includes(':T:')" "a bank transaction row"
    Wait-Js "(document.querySelector('aside.card') || {innerText: ''}).innerText.includes('Text on the document')" "evidence panel open for that chip"
    Start-Sleep -Milliseconds 600
    $panel = Invoke-Js "(() => { const h = [...document.querySelectorAll('h2,h3')].find(x => x.textContent.includes('$ev')); return h ? h.parentElement.innerText.replace(/\s+/g,' ').slice(0, 700) : '(no panel)'; })()"
    Write-Log "  panel says: $panel"
    Assert-Js "!document.body.innerText.includes('DEV ONLY demo evidence')" "the row comes from the store, not from the dev placeholder"
    Save-Shot "SD-02-evidence-from-the-store"
    Invoke-Js "(() => { [...document.querySelectorAll('a')].find(x => x.textContent.trim() === 'Upload documents').click(); return true; })()" | Out-Null
    Wait-Js "document.querySelector('#upload-title')" "upload screen open"
    Assert-Js "$(Text-Has $seeded) && $(Text-Has 'Other documents are stored but not read yet.')" "seeded note and what the upload reads on the upload screen"
    Save-Shot "SD-03-upload"
    Write-Log "RESULT: note on every screen checked, evidence row read from the store"
}
finally {
    try { $ws.Dispose() } catch {}
    try { Stop-Process -Id $proc.Id -Force } catch {}
    Start-Sleep -Milliseconds 500
    Remove-Item -Recurse -Force $profileDir -ErrorAction SilentlyContinue
}
