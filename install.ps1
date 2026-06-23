<#
.SYNOPSIS
    MemoryCollection — one-shot installer (idempotent)
.DESCRIPTION
    Detects or clones the MemoryCollection repository, creates a Python 3.11+
    virtual environment, installs all dependencies, downloads the Playwright
    Chromium browser, creates the local.env template, and ensures runtime
    directories exist.

    Safe to re-run. Already-completed steps are skipped. This script is the
    single entry point that turns 6 manual steps into one command.

    Equivalent to EverMe's "npm install -g @everme/cli" — the unified
    installer that the AI Agent invokes after reading MC_skill_install.md.

.PARAMETER MCHome
    Target directory for MemoryCollection. Default: auto-detect (searches
    upward from script location for pyproject.toml, then checks Shadow-bundled
    path, then falls back to $HOME\MemoryCollection).
.PARAMETER Python
    Python command to create the venv. Auto-detected by default.
.PARAMETER SkipPlaywright
    Skip the Playwright Chromium download. Use when CDP-attached Chrome is
    sufficient and you want to save ~150 MB.
.PARAMETER OnlyVerify
    Skip all install steps and only run the verification checks.

.EXAMPLE
    # Standard: run from anywhere inside or outside a MemoryCollection checkout
    .\install.ps1

.EXAMPLE
    # Bootstrap: run from anywhere — clones MC then installs
    irm https://raw.githubusercontent.com/riderdecade/MemoryCollection/main/install.ps1 | iex

.EXAMPLE
    # Shadow-bundled
    & "$env:SHADOW_HOME\bundled\memorycollection\install.ps1"

.EXAMPLE
    # Custom location
    .\install.ps1 -MCHome "D:\tools\mc"

.EXAMPLE
    # Verify-only (health check)
    .\install.ps1 -OnlyVerify
#>

[CmdletBinding()]
param(
    [string]$MCHome,
    [string]$Python,
    [switch]$SkipPlaywright,
    [switch]$OnlyVerify
)

$ErrorActionPreference = "Stop"
$script:WarningCount = 0

# ── Helpers ──────────────────────────────────────────────────────────

function Write-Step { param([string]$Text) Write-Host "`n==> $Text" -ForegroundColor Cyan }
function Write-OK   { param([string]$Text) Write-Host "    [OK]    $Text" -ForegroundColor Green }
function Write-SKIP { param([string]$Text) Write-Host "    [SKIP]  $Text" -ForegroundColor DarkGray }
function Write-WARN { param([string]$Text) Write-Host "    [WARN]  $Text" -ForegroundColor Yellow; $script:WarningCount++ }
function Write-FATAL{ param([string]$Text) Write-Host "`n[FATAL] $Text" -ForegroundColor Red; exit 1 }

# ── Locate MC repo root ──────────────────────────────────────────────
# Search upward from script location (or cwd if piped) for pyproject.toml.
# This makes the script work even from deep subdirectories.

function Find-RepoRoot {
    # When run as a file, start from the script's own directory
    $searchFrom = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
    $dir = $searchFrom
    while ($dir) {
        $candidate = Join-Path $dir "pyproject.toml"
        if (Test-Path -LiteralPath $candidate) {
            $content = Get-Content $candidate -Raw -ErrorAction SilentlyContinue
            if ($content -match "memorycollection") {
                return $dir
            }
        }
        $parent = Split-Path -Parent $dir
        if ($parent -eq $dir) { break }
        $dir = $parent
    }
    return $null
}

function Find-MCHome {
    if ($MCHome) {
        Write-OK "Using explicit MCHome: $MCHome"
        return $MCHome
    }

    # Search upward from script/cwd for an existing MC repo
    $found = Find-RepoRoot
    if ($found) {
        Write-OK "Found MemoryCollection repo: $found"
        return $found
    }

    # Shadow-bundled path
    $shadowBundled = Join-Path $env:USERPROFILE ".shadow\bundled\memorycollection"
    if (Test-Path -LiteralPath $shadowBundled) {
        Write-OK "Found Shadow-bundled MemoryCollection: $shadowBundled"
        return $shadowBundled
    }

    # Default
    $default = Join-Path $env:USERPROFILE "MemoryCollection"
    Write-OK "Using default location: $default"
    return $default
}

# ── Clone if needed ──────────────────────────────────────────────────

function Ensure-Cloned {
    param([string]$Root)

    if (Test-Path -LiteralPath (Join-Path $Root ".git")) {
        Write-Step "Repository check"
        Push-Location $Root
        try {
            $branch = (& git branch --show-current 2>$null) -replace '\s',''
            $remote = (& git remote get-url origin 2>$null) -replace '\s',''
            Write-OK "Repository present — branch=$branch, remote=$remote"
        } finally { Pop-Location }
        return
    }

    Write-Step "Cloning MemoryCollection"
    $parent = Split-Path -Parent $Root
    if (-not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    $repoName = Split-Path -Leaf $Root
    Push-Location $parent
    try {
        git clone https://github.com/riderdecade/MemoryCollection.git $repoName
        if ($LASTEXITCODE -ne 0) {
            Write-FATAL "git clone failed (exit code $LASTEXITCODE). Check network and git installation."
        }
        Write-OK "Cloned to $Root"
    } finally { Pop-Location }
}

# ── Find Python ──────────────────────────────────────────────────────

function Find-Python {
    if ($Python) {
        $result = & $Python --version 2>&1
        if ($LASTEXITCODE -eq 0) {
            Write-OK "Using specified Python: $Python ($($result -replace '\s+',' '))"
            return $Python
        }
        Write-FATAL "Specified Python '$Python' not functional"
    }

    # Try py -3.11 (Windows preferred)
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) {
        $v = & py -3.11 --version 2>&1
        if ($LASTEXITCODE -eq 0) {
            Write-OK "Using py -3.11 ($($v -replace '\s+',' '))"
            return "py -3.11"
        }
        # Try py -3
        $v = & py -3 --version 2>&1
        if ($LASTEXITCODE -eq 0 -and $v -match '3\.(\d+)') {
            if ([int]$Matches[1] -ge 11) {
                Write-OK "Using py -3 ($($v -replace '\s+',' '))"
                return "py -3"
            }
            Write-FATAL "Python 3.$($Matches[1]) found, but 3.11+ is required. Install from https://www.python.org/downloads/"
        }
    }

    # Try python3, python
    foreach ($cmd in @('python3', 'python')) {
        $c = Get-Command $cmd -ErrorAction SilentlyContinue
        if ($c) {
            $v = & $cmd --version 2>&1
            if ($LASTEXITCODE -eq 0 -and $v -match '3\.(\d+)') {
                if ([int]$Matches[1] -ge 11) {
                    Write-OK "Using $cmd ($($v -replace '\s+',' '))"
                    return $cmd
                }
            }
        }
    }
    Write-FATAL "No Python 3.11+ found. Install from https://www.python.org/downloads/ and ensure it is on PATH."
}

# ── Create/verify venv ───────────────────────────────────────────────

function Ensure-Venv {
    param([string]$Root, [string]$PyCmd)

    $venvPython = Join-Path $Root ".venv\Scripts\python.exe"

    if (Test-Path -LiteralPath $venvPython) {
        $v = & $venvPython --version 2>&1
        if ($LASTEXITCODE -eq 0) {
            Write-OK ".venv present and functional ($($v -replace '\s+',' '))"
            return $venvPython
        }
        Write-WARN ".venv found but broken — recreating"
        Remove-Item -Recurse -Force (Join-Path $Root ".venv")
    }

    Write-Step "Creating virtual environment"
    Push-Location $Root
    try {
        if ($PyCmd -match '^py ') {
            $pyArgs = -split $PyCmd
            & py @($pyArgs[1]) -m venv .venv
        } else {
            & $PyCmd -m venv .venv
        }
        if ($LASTEXITCODE -ne 0) {
            Write-FATAL "venv creation failed. Ensure the Python venv module is available."
        }
        if (-not (Test-Path -LiteralPath $venvPython)) {
            Write-FATAL "venv created but python.exe not found at $venvPython"
        }
        Write-OK ".venv created"
    } finally { Pop-Location }
    return $venvPython
}

# ── Pip install ──────────────────────────────────────────────────────

function Invoke-PipInstall {
    param([string]$VenvPython, [string]$Root)

    Write-Step "Installing Python dependencies"
    Push-Location $Root

    & $VenvPython -m pip install --upgrade pip 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-WARN "pip upgrade had non-zero exit; continuing anyway"
    } else {
        Write-OK "pip upgraded"
    }

    $pipOutput = & $VenvPython -m pip install -e ".[dev]" 2>&1
    if ($LASTEXITCODE -ne 0) {
        $pipOutput -split "`n" | Where-Object { $_ -match "error:" } | ForEach-Object { Write-Host "    pip: $_" -ForegroundColor Red }
        Write-FATAL "pip install failed. Check the errors above."
    }
    Write-OK "memorycollection installed (editable + dev deps)"

    Pop-Location
}

# ── Playwright Chromium ──────────────────────────────────────────────

function Invoke-PlaywrightInstall {
    param([string]$VenvPython)

    if ($SkipPlaywright) {
        Write-SKIP "Playwright Chromium (--skip-playwright flag)"
        return
    }

    Write-Step "Installing Playwright Chromium (~150 MB)"
    & $VenvPython -m playwright install chromium 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-WARN "Playwright chromium install had non-zero exit. CDP-attached Chrome may still work."
    } else {
        Write-OK "Playwright Chromium installed"
    }
}

# ── Runtime directories ──────────────────────────────────────────────

function New-RuntimeDirs {
    param([string]$Root)

    Write-Step "Ensuring runtime directories"
    $dirs = @(
        (Join-Path $Root "runtime\agent_runs"),
        (Join-Path $Root "data")
    )
    foreach ($d in $dirs) {
        if (-not (Test-Path -LiteralPath $d)) {
            New-Item -ItemType Directory -Path $d -Force | Out-Null
            Write-OK "Created: $d"
        } else {
            Write-SKIP "Exists: $d"
        }
    }
}

# ── local.env template ───────────────────────────────────────────────

function New-LocalEnv {
    param([string]$Root)

    $envPath = Join-Path $Root "local.env"
    $examplePath = Join-Path $Root "local.env.example"

    if (Test-Path -LiteralPath $envPath) {
        Write-OK "local.env already present"
        return
    }

    if (Test-Path -LiteralPath $examplePath) {
        Copy-Item $examplePath $envPath
        Write-OK "local.env created from local.env.example"
    } else {
        Write-WARN "local.env.example not found — creating empty local.env"
@"
# MemoryCollection local environment — git-ignored, never commit.
# Add integration API tokens here:
#   NOTION_API_TOKEN=secret_...
#   GITHUB_PERSONAL_ACCESS_TOKEN=ghp_...
#   MEMORY_ARCHITECTURE_BACKEND=hms
#   MEMORY_ARCHITECTURE_ENDPOINT=http://127.0.0.1:9777
"@ | Out-File -FilePath $envPath -Encoding utf8
    }
}

# ── Verification ─────────────────────────────────────────────────────

function Invoke-Verify {
    param([string]$VenvPython, [string]$Root)

    Write-Step "Verification"

    Push-Location $Root

    $helpResult = & $VenvPython -m memorycollection.cli --help 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-FATAL "memorycollection.cli is not functional. Check pip install output."
    }
    Write-OK "memorycollection.cli is importable"

    Write-Host "    Running doctor..."
    $doctorResult = & $VenvPython -m memorycollection.cli doctor --store data\memory_store.json --raw-dir runtime\agent_runs 2>&1
    $doctorExit = $LASTEXITCODE
    if ($doctorExit -eq 0) {
        Write-OK "doctor passed"
    } else {
        if ($doctorResult -match "OpenCLI.*ok=false.*required=false") {
            Write-OK "doctor passed (OpenCLI not installed — non-fatal)"
        } else {
            Write-WARN "doctor exit code = $doctorExit (check output above)"
        }
    }

    Write-Host "    Checking capabilities..."
    $capOutput = & $VenvPython -m memorycollection.cli capabilities 2>&1
    if ($LASTEXITCODE -eq 0 -and $capOutput -match "web_llm_migration") {
        Write-OK "capabilities reports web_llm_migration"
    } else {
        Write-WARN "capabilities check incomplete"
    }

    Pop-Location

    Write-Host "`n$( '=' * 50 )" -ForegroundColor Cyan
    if ($script:WarningCount -gt 0) {
        Write-Host "Installation complete with $script:WarningCount warnings." -ForegroundColor Yellow
    } else {
        Write-Host "MemoryCollection installed successfully!" -ForegroundColor Green
    }
    Write-Host "Location: $Root" -ForegroundColor White
    Write-Host "Python:   $VenvPython" -ForegroundColor White
    Write-Host "`nNext steps:"
    Write-Host "  1. Start CDP Chrome: .\skills\memorycollection-skill\scripts\start_debug_chrome.ps1"
    Write-Host "  2. Verify CDP:       $VenvPython -m memorycollection.cli cdp-status"
    Write-Host "  3. Check providers:  $VenvPython -m memorycollection.cli check-logins --provider chatgpt --provider gemini"
    Write-Host "  4. Run a migration:  $VenvPython -m memorycollection.cli migrate-fresh --store data\memory_store.json --source-provider chatgpt --target-provider gemini --raw-dir runtime\agent_runs --transport cdp"
    Write-Host "$( '=' * 50 )`n" -ForegroundColor Cyan
}

# ── Main ─────────────────────────────────────────────────────────────

$started = Get-Date
Write-Host "MemoryCollection Installer v2" -ForegroundColor Magenta
Write-Host "Started at: $($started.ToString('yyyy-MM-dd HH:mm:ss'))`n"

$Root = Find-MCHome

if ($OnlyVerify) {
    Write-Step "Verify-only mode — skipping installation steps"
    $PyCmd = Find-Python
    $venvPython = Join-Path $Root ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $venvPython)) {
        Write-FATAL ".venv not found at $venvPython. Run without -OnlyVerify first."
    }
    Invoke-Verify $venvPython $Root
    exit 0
}

Ensure-Cloned $Root
$PyCmd = Find-Python
$venvPython = Ensure-Venv $Root $PyCmd
Invoke-PipInstall $venvPython $Root
Invoke-PlaywrightInstall $venvPython
New-RuntimeDirs $Root
New-LocalEnv $Root
Invoke-Verify $venvPython $Root

$elapsed = (Get-Date) - $started
Write-Host "Total time: $($elapsed.TotalSeconds.ToString('0'))s" -ForegroundColor DarkGray
