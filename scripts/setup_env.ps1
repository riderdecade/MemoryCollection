Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = Split-Path -Parent $ScriptDir
$SetupScript = Join-Path $Root "scripts\windows\setup_env.ps1"

& $SetupScript @args
