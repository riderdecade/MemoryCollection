Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ScriptsDir = Split-Path -Parent $ScriptDir
$Root = Split-Path -Parent $ScriptsDir
Set-Location $Root

$RuntimeDir = Join-Path $Root "runtime"
$PidPath = Join-Path $RuntimeDir "memorycollector.pid"
$OutLog = Join-Path $RuntimeDir "memorycollector.out.log"
$ErrLog = Join-Path $RuntimeDir "memorycollector.err.log"
$Url = "http://127.0.0.1:8766"
$HealthUrl = "$Url/api/health"
$SetupScript = Join-Path $Root "scripts\windows\setup_env.ps1"

if (-not (Test-Path $RuntimeDir)) {
    New-Item -ItemType Directory -Path $RuntimeDir | Out-Null
}

function Test-MemoryCollectorReady {
    try {
        $response = Invoke-RestMethod -Uri $HealthUrl -Method Get -TimeoutSec 2
        return $response.ok -eq $true
    }
    catch {
        return $false
    }
}

if (Test-MemoryCollectorReady) {
    Start-Process $Url
    exit 0
}

$VenvPython = & $SetupScript

Write-Host "Starting MemoryCollector..."
$arguments = @("-m", "uvicorn", "memorycollector.app:app", "--host", "127.0.0.1", "--port", "8766")
$process = Start-Process -FilePath $VenvPython -ArgumentList $arguments -WorkingDirectory $Root -PassThru -RedirectStandardOutput $OutLog -RedirectStandardError $ErrLog
$process.Id | Set-Content -Path $PidPath -Encoding ASCII

for ($attempt = 0; $attempt -lt 30; $attempt++) {
    if (Test-MemoryCollectorReady) {
        Start-Process $Url
        Write-Host "MemoryCollector opened at $Url"
        exit 0
    }
    Start-Sleep -Milliseconds 500
}

Write-Host "MemoryCollector did not become ready. Check logs in runtime/."
exit 1