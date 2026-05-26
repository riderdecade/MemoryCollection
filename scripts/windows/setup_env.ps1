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
        py -3 -m venv (Join-Path $Root ".venv")
    }
    else {
        python -m venv (Join-Path $Root ".venv")
    }
}

Write-Host "Installing MemoryCollector dependencies..."
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -e ".[dev]"
& $VenvPython -m playwright install chromium

Write-Output $VenvPython