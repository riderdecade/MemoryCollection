param(
    [string]$ChromePath = "C:\Program Files\Google\Chrome\Application\chrome.exe",
    [int]$Port = 9222,
    [string]$ProfileDir = "",
    [switch]$UseDefaultProfile,
    [string[]]$Urls = @("about:blank")
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $ChromePath)) {
    throw "Chrome was not found at: $ChromePath"
}

if ($UseDefaultProfile) {
    $ProfileDir = Join-Path $env:LOCALAPPDATA "Google\Chrome\User Data"
} elseif ([string]::IsNullOrWhiteSpace($ProfileDir)) {
    $repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..\..")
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
