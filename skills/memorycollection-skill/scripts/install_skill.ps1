param(
    [string]$Destination = (Join-Path $env:USERPROFILE ".codex\skills\memorycollection-skill")
)

$ErrorActionPreference = "Stop"

$skillRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$destinationParent = Split-Path -Parent $Destination
New-Item -ItemType Directory -Force -Path $destinationParent | Out-Null

if (Test-Path -LiteralPath $Destination) {
    Remove-Item -LiteralPath $Destination -Recurse -Force
}

Copy-Item -LiteralPath $skillRoot -Destination $Destination -Recurse
Write-Output "Installed MemoryCollectionSkill to $Destination"
