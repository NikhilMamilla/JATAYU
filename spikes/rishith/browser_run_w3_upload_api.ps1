param(
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$BaseUrl = "http://127.0.0.1:5173",
    [int]$Port = 9334,
    [string]$RepoInWsl = "~/JATAYU",
    [Parameter(Mandatory = $true)][string]$CaseId,
    [Parameter(Mandatory = $true)][string]$FilesDir
)
# Browser run of the upload screen on the REAL upload API (W3-RS-03). Prepare the case and the files first with
# `spikes/rishith/upload_run_helper.py prepare`; the API runs in store mode with SAAKSHYA_ORIGINALS_DIR set (SETUP
# section 7b). Synthetic data only. The officer1 dev password is read from the API container log, and the password of the
# protected PDF from the environment variable UPLOAD_RUN_PDF_PASSWORD; neither is ever written.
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
function Text-Has([string]$s) { return "document.body.innerText.includes('$s')" }
function Send-File([string]$slot, [string]$name) {
    Invoke-Js "(() => { const s = document.querySelector('#slot'); const set = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; set.call(s, '$slot'); s.dispatchEvent(new Event('change', { bubbles: true })); return true; })()" | Out-Null
    if ($slot -eq "BANK_STATEMENT") {
        # the officer states whose account it is (R-HK-13); synthetic values
        foreach ($pair in @(@("#bank-role", "APPLICANT"), @("#bank-account-type", "CURRENT"))) {
            Invoke-Js "(() => { const s = document.querySelector('$($pair[0])'); const set = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; set.call(s, '$($pair[1])'); s.dispatchEvent(new Event('change', { bubbles: true })); return true; })()" | Out-Null
        }
        Set-Field "#bank-holder" "Synthetic Traders"
        Set-Field "#bank-ifsc" "SYNT0000001"
    }
    $doc = Invoke-Cdp "DOM.getDocument"
    $node = Invoke-Cdp "DOM.querySelector" @{ nodeId = $doc["root"]["nodeId"]; selector = "#file" }
    Invoke-Cdp "DOM.setFileInputFiles" @{ nodeId = $node["nodeId"]; files = [string[]]@([IO.Path]::Combine($FilesDir, $name)) } | Out-Null
    Wait-Js "!$($findButton.Replace('LABEL', "'Upload'")).disabled" "$name chosen for $slot"
    Click-Button "Upload"
}
$pdfPw = $env:UPLOAD_RUN_PDF_PASSWORD
if (-not $pdfPw) { throw "UPLOAD_RUN_PDF_PASSWORD is not set" }
try {
    Invoke-Cdp "Page.enable" | Out-Null
    Invoke-Cdp "Emulation.setDeviceMetricsOverride" @{ width = 1280; height = 900; deviceScaleFactor = 1; mobile = $false } | Out-Null
    $ver = Invoke-RestMethod "http://127.0.0.1:$Port/json/version"
    Write-Log "Upload screen on the real API, $((Get-Date).ToUniversalTime().ToString('yyyy-MM-dd HH:mm')) UTC, $($ver.Browser) (headless), UI $BaseUrl, API in store mode; synthetic files"
    Invoke-Cdp "Page.navigate" @{ url = "$BaseUrl/login" } | Out-Null
    Wait-Js "document.querySelector('#username')" "login page"
    Set-Field "#username" "officer1"
    Set-Field "#password" $pw
    Click-Button "Sign in"
    Wait-Js "[...document.querySelectorAll('a')].some(x => x.textContent.trim() === '$CaseId')" "case list with the new case"
    Invoke-Js "(() => { [...document.querySelectorAll('a')].find(x => x.textContent.trim() === '$CaseId').click(); return true; })()" | Out-Null
    Wait-Js "[...document.querySelectorAll('a')].some(x => x.textContent.trim() === 'Upload documents')" "case page with the upload link"
    Invoke-Js "(() => { [...document.querySelectorAll('a')].find(x => x.textContent.trim() === 'Upload documents').click(); return true; })()" | Out-Null
    Wait-Js "document.querySelector('#upload-title')" "upload screen open"
    Assert-Js "!$(Text-Has 'STUB') && $(Text-Has 'Other documents are stored but not read yet.')" "no STUB note; what is read and what is not is written on the screen"
    Save-Shot "UP-01-upload-screen"

    Send-File "UDYAM" "udyam.pdf"
    Wait-Js "$(Text-Has 'Uploaded: Udyam certificate')" "Udyam certificate stored by the server"
    Assert-Js "!$(Text-Has 'STUB-DOC') && !$(Text-Has 'udyam.pdf')" "the document id is the server's, and no file name is shown"
    Save-Shot "UP-02-stored"
    Click-Button "Upload another document"
    Send-File "UDYAM" "udyam.pdf"
    Wait-Js "$(Text-Has 'already uploaded to this case')" "the same file again is reported as a duplicate"
    Click-Button "Upload another document"
    Send-File "FINANCIAL_STATEMENTS" "large.pdf"
    Wait-Js "$(Text-Has 'Uploaded: Financial statements')" "a file of more than one part stored" 60000
    Click-Button "Upload another document"
    Send-File "BANK_STATEMENT" "bank.pdf"
    Wait-Js "$(Text-Has 'Uploaded: Bank statement')" "bank statement stored" 60000
    Click-Button "Upload another document"
    Send-File "KYC" "not-a-pdf.pdf"
    Wait-Js "$(Text-Has 'Code E-UPL-002')" "a file that is not a PDF is refused in words"
    Save-Shot "UP-03-not-a-pdf"
    Send-File "KYC" "protected.pdf"
    Wait-Js "document.querySelector('#pdf-password')" "password asked for the protected file"
    Set-Field "#pdf-password" ([guid]::NewGuid().ToString())
    Click-Button "Open the file"
    Wait-Js "$(Text-Has 'Wrong passwords so far: 1 of 3')" "a wrong password is counted"
    Assert-Js "document.querySelector('#pdf-password').value === ''" "the password field is empty again"
    Save-Shot "UP-04-password"
    Set-Field "#pdf-password" $pdfPw
    Click-Button "Open the file"
    Wait-Js "$(Text-Has 'Uploaded: KYC record')" "the right password stores the file"
    Assert-Js "!document.documentElement.outerHTML.includes('$pdfPw')" "the password is nowhere in the page"
    Write-Log "RESULT: every upload step passed on the real API"
}
finally {
    try { $ws.Dispose() } catch {}
    try { Stop-Process -Id $proc.Id -Force } catch {}
    Start-Sleep -Milliseconds 500
    Remove-Item -Recurse -Force $profileDir -ErrorAction SilentlyContinue
}
