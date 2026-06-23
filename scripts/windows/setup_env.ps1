Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ScriptsDir = Split-Path -Parent $ScriptDir
$Root = Split-Path -Parent $ScriptsDir
$RuntimeDir = Join-Path $Root "runtime"
$DataDir = Join-Path $Root "data"
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $RuntimeDir)) {
    New-Item -ItemType Directory -Path $RuntimeDir | Out-Null
}

if (-not (Test-Path $DataDir)) {
    New-Item -ItemType Directory -Path $DataDir | Out-Null
}

if (-not (Test-Path $VenvPython)) {
    Write-Host "Creating local virtual environment..."
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) {
        py -3 -m venv (Join-Path $Root ".venv") | Out-Host
    }
    else {
        python -m venv (Join-Path $Root ".venv") | Out-Host
    }
}

Write-Host "Installing MemoryCollection dependencies..."
& $VenvPython -m pip install --upgrade pip | Out-Host
& $VenvPython -m pip install -e ".[dev]" | Out-Host
& $VenvPython -m playwright install chromium | Out-Host

Write-Output $VenvPython