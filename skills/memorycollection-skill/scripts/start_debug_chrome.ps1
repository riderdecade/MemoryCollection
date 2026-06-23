param(
    [string]$ChromePath = "",
    [int]$Port = 9222,
    [string]$ProfileDir = "",
    [switch]$UseDefaultProfile,
    [string[]]$Urls = @("about:blank")
)

$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..\..")
$venvPython = Join-Path $repoRoot ".venv\Scripts\python.exe"

$detectedProfileDir = ""
if (-not $ChromePath) {
    if (Test-Path -LiteralPath $venvPython) {
        try {
            $lines = & $venvPython -m memorycollection.cli find-browser 2>$null
            foreach ($line in $lines) {
                if ($line -match '^path=(.+)$') { $ChromePath = $Matches[1] }
                if ($line -match '^profile=(.+)$') { $detectedProfileDir = $Matches[1] }
            }
        } catch { }
    }
    if (-not $ChromePath) {
        foreach ($candidate in @(
            "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
            "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
            "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
            "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
            "$env:ProgramFiles\BraveSoftware\Brave-Browser\Application\brave.exe"
        )) {
            if (Test-Path -LiteralPath $candidate) { $ChromePath = $candidate; break }
        }
    }
}

if (-not $ChromePath -or -not (Test-Path -LiteralPath $ChromePath)) {
    throw "No Chromium-family browser found. Pass -ChromePath C:\path\to\chrome.exe explicitly."
}

if ($UseDefaultProfile) {
    if ($detectedProfileDir) {
        $ProfileDir = [System.Environment]::ExpandEnvironmentVariables($detectedProfileDir)
    } else {
        $ProfileDir = Join-Path $env:LOCALAPPDATA "Google\Chrome\User Data"
    }
} elseif ([string]::IsNullOrWhiteSpace($ProfileDir)) {
    $ProfileDir = Join-Path $repoRoot "runtime\debug-chrome-profile"
}

New-Item -ItemType Directory -Force -Path $ProfileDir | Out-Null

$args = @(
    "--remote-debugging-port=$Port",
    "--user-data-dir=`"$ProfileDir`"",
    "--no-first-run",
    "--new-window"
)

if ($UseDefaultProfile) {
    $args += "--profile-directory=Default"
}

$args += $Urls

Start-Process -FilePath $ChromePath -ArgumentList $args

$versionUrl = "http://127.0.0.1:$Port/json/version"
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $version = Invoke-RestMethod -Uri $versionUrl -TimeoutSec 2
        Write-Output "CDP ready: $versionUrl"
        $version | ConvertTo-Json -Depth 4
        exit 0
    } catch {
        # Keep polling until Chrome opens the DevTools endpoint.
    }
}

throw "Chrome started, but CDP did not become ready at $versionUrl"
