Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ScriptsDir = Split-Path -Parent $ScriptDir
$Root = Split-Path -Parent $ScriptsDir
Set-Location $Root

$RuntimeDir = Join-Path $Root "runtime"
$PidPath = Join-Path $RuntimeDir "memorycollection.pid"
$OutLog = Join-Path $RuntimeDir "memorycollection.out.log"
$ErrLog = Join-Path $RuntimeDir "memorycollection.err.log"
$Url = "http://127.0.0.1:8766"
$HealthUrl = "$Url/api/health"
$SetupScript = Join-Path $Root "scripts\windows\setup_env.ps1"

if (-not (Test-Path $RuntimeDir)) {
    New-Item -ItemType Directory -Path $RuntimeDir | Out-Null
}

function Test-MemoryCollectionReady {
    try {
        $response = Invoke-RestMethod -Uri $HealthUrl -Method Get -TimeoutSec 2
        return $response.ok -eq $true
    }
    catch {
        return $false
    }
}

if (Test-MemoryCollectionReady) {
    Start-Process $Url
    exit 0
}

$VenvPython = & $SetupScript
$env:PYTHONPATH = Join-Path $Root "src"

Write-Host "Starting MemoryCollection..."
$arguments = @("-m", "uvicorn", "memorycollection.app:app", "--host", "127.0.0.1", "--port", "8766")
$process = Start-Process -FilePath $VenvPython -ArgumentList $arguments -WorkingDirectory $Root -PassThru -RedirectStandardOutput $OutLog -RedirectStandardError $ErrLog
$process.Id | Set-Content -Path $PidPath -Encoding ASCII

for ($attempt = 0; $attempt -lt 30; $attempt++) {
    if (Test-MemoryCollectionReady) {
        Start-Process $Url
        Write-Host "MemoryCollection opened at $Url"
        exit 0
    }
    Start-Sleep -Milliseconds 500
}

Write-Host "MemoryCollection did not become ready. Check logs in runtime/."
exit 1
