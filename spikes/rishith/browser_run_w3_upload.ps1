param(
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$BaseUrl = "http://127.0.0.1:5173",
    [int]$Port = 9337,
    [string]$RepoInWsl = "~/JATAYU",
    [string]$CaseId = "CASE-A001"
)
# Browser run of the upload screen (W3-RS-03) on the DEV ONLY demo stack (SETUP section 7, demo data). The screen runs on
# its in-browser STUB client (start the web container with VITE_UPLOAD_BACKEND=stub; since 21 Dec the default is the real
# API, see browser_run_w3_upload_api.ps1), so nothing is stored or sent to the server. Signs in as
# officer1, uploads a small hand-made PDF, then a hand-made PDF marked as password-protected, and gives three wrong
# passwords (random GUIDs made at run time). The dev password is read from the API container log at run time and is never
# written to any file, screenshot or log. Synthetic data only.
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Web.Extensions
$json = New-Object System.Web.Script.Serialization.JavaScriptSerializer
$json.MaxJsonLength = [int]::MaxValue
New-Item -ItemType Directory -Force $OutDir | Out-Null
$log = Join-Path $OutDir "run_log.txt"
Set-Content -Path $log -Value "" -Encoding utf8
function Write-Log([string]$line) { Add-Content -Path $log -Value $line -Encoding utf8; Write-Output $line }

$ErrorActionPreference = "Continue"
$password = (wsl -d Ubuntu -- bash -lc "cd $RepoInWsl && bash spikes/rishith/browser_run_dev_password.sh" | Where-Object { $_ -match '^\S{8,}$' } | Select-Object -Last 1)
$ErrorActionPreference = "Stop"
if (-not $password) { throw "could not read the officer1 dev password from the API container log" }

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
# Two small hand-made PDFs, written into the output folder at run time (not real documents).
$plainPdf = Join-Path $OutDir "stub-plain.pdf"
$lockedPdf = Join-Path $OutDir "stub-password-protected.pdf"
$ascii = [Text.Encoding]::ASCII
[IO.File]::WriteAllBytes($plainPdf, $ascii.GetBytes("%PDF-1.4`n1 0 obj << /Type /Page >> endobj`n2 0 obj << /Type /Page >> endobj`n%%EOF`n"))
[IO.File]::WriteAllBytes($lockedPdf, $ascii.GetBytes("%PDF-1.4`n1 0 obj << /Type /Page >> endobj`ntrailer << /Encrypt 5 0 R >>`n%%EOF`n"))
function Set-FileInput([string]$path) {
    $doc = Invoke-Cdp "DOM.getDocument" @{ depth = 0 }
    $node = Invoke-Cdp "DOM.querySelector" @{ nodeId = $doc["root"]["nodeId"]; selector = "#file" }
    Invoke-Cdp "DOM.setFileInputFiles" @{ nodeId = $node["nodeId"]; files = @($path) } | Out-Null
    Write-Log "  file chosen: $(Split-Path $path -Leaf)" | Out-Host
}
$bodyText = "document.body.innerText"

try {
    Invoke-Cdp "Page.enable" | Out-Null
    Invoke-Cdp "DOM.enable" | Out-Null
    $ver = Invoke-RestMethod "http://127.0.0.1:$Port/json/version"
    Write-Log "Upload screen browser run, $((Get-Date).ToUniversalTime().ToString('yyyy-MM-dd HH:mm')) UTC, $($ver.Browser) (headless), UI $BaseUrl, DEV ONLY demo data (synthetic), STUB upload client"

    Write-Log "1 officer1 opens the upload screen from $CaseId and uploads a PDF"
    Invoke-Cdp "Page.navigate" @{ url = "$BaseUrl/login" } | Out-Null
    Wait-Js "document.querySelector('#username') && $bodyText.includes('SYNTHETIC')" "login page with the synthetic banner"
    Set-Field "#username" "officer1"
    Set-Field "#password" $password
    Click-Button "Sign in"
    Wait-Js "$bodyText.includes('Cases')" "officer1 signed in"
    Invoke-Cdp "Page.navigate" @{ url = "$BaseUrl/cases/$CaseId" } | Out-Null
    Wait-Js "[...document.querySelectorAll('a')].some(a => a.textContent.trim() === 'Upload documents')" "case page has the Upload documents link"
    Invoke-Js "(() => { [...document.querySelectorAll('a')].find(a => a.textContent.trim() === 'Upload documents').click(); return true; })()" | Out-Null
    Wait-Js "document.querySelector('#upload-title') && document.querySelector('#file')" "upload screen shown"
    Assert-Js "$bodyText.includes('STUB: this screen uses an in-browser stand-in')" "the screen says STUB in words"
    Invoke-Js "(() => { const s = document.querySelector('#slot'); const set = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; set.call(s, 'UDYAM'); s.dispatchEvent(new Event('change', { bubbles: true })); return true; })()" | Out-Null
    Set-FileInput $plainPdf
    Click-Button "Upload"
    Wait-Js "$bodyText.includes('Uploaded: Udyam certificate')" "upload finished"
    Assert-Js "$bodyText.includes('2 pages') && $bodyText.includes('STUB-DOC-')" "pages and document id shown"
    Assert-Js "!$bodyText.includes('stub-plain.pdf')" "no file name on screen"
    Save-Shot "UP-01-uploaded"

    Write-Log "2 a password-protected PDF: the prompt, three wrong passwords, then E-UPL-009"
    Click-Button "Upload another document"
    Wait-Js "document.querySelector('#file')" "form back"
    Set-FileInput $lockedPdf
    Click-Button "Upload"
    Wait-Js "$bodyText.includes('This PDF is password-protected')" "password prompt shown"
    Assert-Js "$bodyText.includes('Wrong passwords so far: 0 of 3. 3 attempts left.')" "attempt count shown"
    Assert-Js "document.querySelector('#pdf-password').type === 'password'" "password field hides what is typed"
    Save-Shot "UP-02-password-prompt"
    for ($i = 1; $i -le 3; $i++) {
        Set-Field "#pdf-password" ([guid]::NewGuid().ToString())
        Click-Button "Open the file"
        if ($i -lt 3) {
            Wait-Js "$bodyText.includes('Wrong passwords so far: $i of 3.')" "wrong password $i counted"
            Assert-Js "document.querySelector('#pdf-password').value === ''" "field cleared after try $i"
        }
    }
    Wait-Js "$bodyText.includes('Too many wrong passwords for this file.') && $bodyText.includes('E-UPL-009')" "third wrong password ends the prompt (E-UPL-009)"
    Assert-Js "!document.querySelector('#pdf-password')" "no password field after E-UPL-009"
    Save-Shot "UP-03-attempts-used-up"
    Write-Log "RESULT: upload screen passed on the STUB client (upload, password prompt, three wrong passwords, E-UPL-009)"
}
finally {
    try { $ws.Dispose() } catch {}
    try { Stop-Process -Id $proc.Id -Force } catch {}
    Start-Sleep -Milliseconds 500
    Remove-Item -Recurse -Force $profileDir -ErrorAction SilentlyContinue
    Remove-Item -Force $plainPdf, $lockedPdf -ErrorAction SilentlyContinue
}
