Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ScriptsDir = Split-Path -Parent $ScriptDir
$Root = Split-Path -Parent $ScriptsDir
Set-Location $Root

$RuntimeDir = Join-Path $Root "runtime"
$SetupScript = Join-Path $Root "scripts\windows\setup_env.ps1"

if (-not (Test-Path $RuntimeDir)) {
    New-Item -ItemType Directory -Path $RuntimeDir | Out-Null
}

$VenvPython = & $SetupScript

Write-Host "Starting MemoryCollector at http://127.0.0.1:8766"
& $VenvPython -m uvicorn memorycollector.app:app --host 127.0.0.1 --port 8766 --reload