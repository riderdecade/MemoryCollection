Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ScriptsDir = Split-Path -Parent $ScriptDir
$Root = Split-Path -Parent $ScriptsDir
Set-Location $Root

$RuntimeDir = Join-Path $Root "runtime"
$PidPath = Join-Path $RuntimeDir "memorycollection.pid"
$ShutdownUrl = "http://127.0.0.1:8766/api/service/shutdown"

try {
    Invoke-RestMethod -Uri $ShutdownUrl -Method Post -TimeoutSec 3 | Out-Null
    Write-Host "Shutdown requested through local API."
}
catch {
    Write-Host "Local API was not reachable; using PID fallback if available."
}

Start-Sleep -Milliseconds 700

if (Test-Path $PidPath) {
    $rawPid = Get-Content $PidPath -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($rawPid) {
        $processId = [int]$rawPid
        $process = Get-Process -Id $processId -ErrorAction SilentlyContinue
        if ($process) {
            Stop-Process -Id $processId -Force
            Write-Host "Stopped MemoryCollection process $processId."
        }
    }
    Remove-Item $PidPath -Force -ErrorAction SilentlyContinue
}

Write-Host "MemoryCollection is closed."