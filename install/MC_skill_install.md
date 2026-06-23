---
name: memorycollection-install
description: One-shot MemoryCollection install for any AI Agent — clones repo, creates Python venv, installs dependencies, sets up CDP browser, verifies readiness, and runs first migration smoke check. This single file is the complete installer.
version: 3
keywords: [memorycollection, memory, migration, cdp, chrome, chatgpt, gemini, deepseek, kimi, install, setup, shadow, skill, one-click, deploy, verified]
audience: ai-agent
---

# MemoryCollection Install — Agent Skill

This document is the **canonical install contract** for an AI agent setting up MemoryCollection on a user's machine. **It is the only file the user needs.** The agent's job is to follow the state machine defined here — not to improvise.

**Goal:** from this single Markdown file, an agent can detect the environment, install everything, verify, and hand off a working MemoryCollection.

**What this skill IS:**
- A deterministic install-and-verify runbook with explicit branch conditions.
- A state machine where the agent follows status → action transitions.
- The single source of truth for "is MemoryCollection ready?"

**What this skill IS NOT:**
- A runtime API reference — after install, the Agent reads `skills/memorycollection-skill/SKILL.md`.
- A provider login bypass — the user must complete login, CAPTCHA, MFA in-browser.
- A credential store — never ask for passwords or tokens in chat.

**Design principle:** at most one browser click from the user. Everything else is automated.

---

## How To Use This File (For The Human)

**You only need this one file.** Copy its entire content and send it to your AI agent with:

```
按照下面的文档，在我的机器上安装 MemoryCollection
```

The agent will handle everything. **What you need:**
- Google Chrome (or Edge/Brave)
- Python 3.11+ — https://www.python.org/downloads/
- Git — https://git-scm.com/downloads
- Log in to your LLM accounts when the Chrome window opens

That's it. No passwords or tokens in chat.

---

## AGENT INSTRUCTIONS START HERE

> **Critical directory rule:** The Agent MUST define `$MC_HOME` once at the start. The default is `$env:USERPROFILE\MemoryCollection`. If the user wants a different location (e.g. `D:\tools\mc` or `~/projects/MemoryCollection`), set `$MC_HOME` to that path. Every code block below starts with `Set-Location $MC_HOME`. This ONE variable is the anchor for all relative paths (`.\.venv\Scripts\python.exe`, `.\install.ps1`, `.\skills\...`, `data\...`, `runtime\...`). Never hardcode the path — always use `$MC_HOME`.

---

## 0. Branch Selection

### 0.1 Which branch?

Check in order:

| # | Condition | Branch |
|---|-----------|--------|
| 1 | `.venv\Scripts\python.exe` exists AND running `.\.venv\Scripts\python.exe -m memorycollection.cli --help` succeeds | **Update** → §1C |
| 2 | Neither of the above | **Fresh install** → go to §0.2, then §0.3 (prerequisites check), then §1A (Windows) or §1B (Unix) |

### 0.2 OS Detection

Determine which platform-specific section to use:

| Check | Platform |
|-------|----------|
| `$env:OS` contains "Windows" OR `uname -s` contains "MINGW" / "MSYS" | Windows → §1A |
| `uname -s` contains "Darwin" | macOS → §1B |
| `uname -s` contains "Linux" | Linux → §1B |

**Never run PowerShell syntax in a Unix shell or vice versa.**

### 0.3 Prerequisites Check (MANDATORY before git clone)

The Agent MUST verify these BEFORE attempting any install step. Report failures immediately — don't proceed.

```powershell
# --- Python 3.11+ ---
$PyFound = $false
foreach ($c in @("python3.11", "python3.12", "python3.13", "python3", "python")) {
    try {
        $v = & $c --version 2>&1
        if ($LASTEXITCODE -eq 0 -and $v -match '3\.(\d+)' -and [int]$Matches[1] -ge 11) {
            Write-Host "[OK] Python: $c ($($v.Trim()))"
            $PyFound = $true; break
        }
    } catch {}
}
if (-not $PyFound) { Write-Host "[MISSING] Python 3.11+ — install from https://www.python.org/downloads/"; exit 1 }

# --- Git ---
try {
    $g = & git --version 2>&1
    if ($LASTEXITCODE -eq 0) { Write-Host "[OK] Git: $($g.Trim())" }
    else { Write-Host "[MISSING] Git — install from https://git-scm.com/downloads"; exit 1 }
} catch { Write-Host "[MISSING] Git"; exit 1 }

# --- Chrome/Chromium ---
$chromePaths = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe",
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
    "$env:ProgramFiles\BraveSoftware\Brave-Browser\Application\brave.exe"
)
$chromeFound = $false
foreach ($p in $chromePaths) { if (Test-Path $p) { Write-Host "[OK] Browser: $p"; $chromeFound = $true; break } }
if (-not $chromeFound) { Write-Host "[WARN] No Chromium browser found at standard paths. Install Chrome or pass --chrome-path later." }

# --- Network (can we reach GitHub?) ---
try {
    $net = Invoke-RestMethod -Uri "https://github.com" -TimeoutSec 10 -Method Head
    Write-Host "[OK] Network: GitHub reachable"
} catch { Write-Host "[WARN] Cannot reach github.com — git clone may fail" }
```

The Agent MUST report the result as:

```text
PREREQUISITES:
[✅/❌] Python 3.11+
[✅/❌] Git
[✅/❌] Chrome/Chromium
[✅/❌] Network
```

**Do NOT proceed to git clone unless Python + Git are both ✅.** Chrome missing is a warning — CDP won't work, but installation can continue.

---

## 1A. Fresh Install — Windows

> The Agent executes the PowerShell block below. It is self-contained: clone, venv, pip, Playwright, local.env, directories, and verification. No other files are needed.

### Step 1: Clone + Install

```powershell
$ErrorActionPreference = "Stop"

# Where MemoryCollection will live.
# DEFAULT: $env:USERPROFILE\MemoryCollection
# CHANGE this if the user wants a different location, e.g.:
#   $MC_HOME = "D:\Tools\MemoryCollection"
#   $MC_HOME = "$env:USERPROFILE\projects\mc"
$MC_HOME = if ($env:MC_HOME) { $env:MC_HOME } else { "$env:USERPROFILE\MemoryCollection" }

# Clone if not already present
if (-not (Test-Path -LiteralPath $MC_HOME)) {
    Write-Host "==> Cloning MemoryCollection to $MC_HOME"
    git clone https://github.com/riderdecade/MemoryCollection.git $MC_HOME
    if ($LASTEXITCODE -ne 0) { throw "git clone failed — check network and git installation" }
}

# All subsequent commands run from the repo root
Set-Location $MC_HOME

# Run the one-shot installer
if (Test-Path -LiteralPath ".\install.ps1") {
    Write-Host "==> Running install.ps1"
    .\install.ps1
    if ($LASTEXITCODE -ne 0) { throw "install.ps1 failed — review output above" }
} else {
    # Fallback: repo cloned before install.ps1 was added to the tree
    Write-Host "[WARN] install.ps1 not found — running inline setup"

    # --- Find a working Python 3.11+ ---
    $PyCmd = $null
    foreach ($c in @('py -3.11', 'py -3', 'python3', 'python')) {
        try {
            $v = & (-split $c) --version 2>&1
            if ($LASTEXITCODE -eq 0 -and $v -match '3\.(\d+)' -and [int]$Matches[1] -ge 11) {
                $PyCmd = $c
                Write-Host "    Using Python: $c ($($v.Trim()))"
                break
            }
        } catch {}
    }
    if (-not $PyCmd) { throw "No Python 3.11+ found. Install from https://www.python.org/downloads/" }

    # --- Create venv ---
    if (-not (Test-Path ".venv\Scripts\python.exe")) {
        $pyArgs = -split $PyCmd
        & $pyArgs[0] @($pyArgs[1]) -m venv .venv 2>&1
        if ($LASTEXITCODE -ne 0) { throw "venv creation failed" }
    }

    # --- pip install ---
    .\.venv\Scripts\python.exe -m pip install --upgrade pip
    .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
    if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

    # --- Playwright ---
    .\.venv\Scripts\python.exe -m playwright install chromium

    # --- local.env template ---
    if (-not (Test-Path "local.env")) { Copy-Item local.env.example local.env }

    # --- Runtime directories ---
    foreach ($d in @("runtime\agent_runs", "data")) {
        if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d -Force | Out-Null }
    }
}

# --- Verify core functionality ---
Write-Host "`n==> Verifying installation"
.\.venv\Scripts\python.exe -m memorycollection.cli doctor --store data\memory_store.json --raw-dir runtime\agent_runs
# doctor exit code may be non-zero for non-fatal reasons (OpenCLI absent).
# A non-zero exit here is acceptable if the output doesn't contain fatal errors.
.\.venv\Scripts\python.exe -m memorycollection.cli capabilities
if ($LASTEXITCODE -ne 0) { throw "capabilities check failed — pip install may be incomplete" }

Write-Host "`nInstallation complete. Location: $MC_HOME"
```

**Agent: if the block throws, read the error message.**
- `git clone failed` → network or git missing → tell user to check
- `No Python 3.11+ found` → tell user to install Python
- `venv creation failed` → Debian may need `apt install python3.11-venv`
- `pip install failed` → check for C++ build tools or try `pip install --upgrade pip setuptools wheel`
- Any other throw → re-run the block; `install.ps1` is idempotent

### Step 2: Verify CDP and Providers

```powershell
Set-Location $MC_HOME
.\.venv\Scripts\python.exe -m memorycollection.cli cdp-status
.\.venv\Scripts\python.exe -m memorycollection.cli check-logins --provider chatgpt --provider gemini --provider deepseek --provider kimi
```

| Output | Action |
|--------|--------|
| CDP reachable | ✅ |
| `Connection refused` | Start CDP Chrome → §3 |
| `likely_logged_in` | ✅ Provider ready |
| `no_tab` | Run `.\.venv\Scripts\python.exe -m memorycollection.cli cdp-open --provider <name>` |
| `login_required` or CAPTCHA/MFA | Send `USER_ACTION_REQUIRED` → §4 |

---

## 1B. Fresh Install — macOS / Linux

```bash
set -euo pipefail
MC_HOME="$HOME/MemoryCollection"

if [ ! -d "$MC_HOME" ]; then
    git clone https://github.com/riderdecade/MemoryCollection.git "$MC_HOME"
fi
cd "$MC_HOME"

# Find Python 3.11+
PY_CMD=""
for cmd in python3.11 python3.12 python3.13 python3; do
    if command -v "$cmd" >/dev/null 2>&1; then
        VER=$("$cmd" --version 2>&1 | grep -oP '\d+\.\d+')
        if [ "$(echo "$VER" | cut -d. -f1)" -ge 3 ] && [ "$(echo "$VER" | cut -d. -f2)" -ge 11 ]; then
            PY_CMD="$cmd"; break
        fi
    fi
done
if [ -z "$PY_CMD" ]; then echo "FATAL: Python 3.11+ required"; exit 1; fi

if [ -f "./install.sh" ]; then
    bash ./install.sh
else
    "$PY_CMD" -m venv .venv
    ./.venv/bin/python -m pip install --upgrade pip
    ./.venv/bin/python -m pip install -e ".[dev]"
    ./.venv/bin/python -m playwright install chromium
    [ ! -f "local.env" ] && cp local.env.example local.env
    mkdir -p runtime/agent_runs data
fi

./.venv/bin/python -m memorycollection.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs
./.venv/bin/python -m memorycollection.cli capabilities
```

Proceed to §2 for CDP and provider verification.

---

## 1C. Update Existing Install

```powershell
Set-Location $MC_HOME
git pull --ff-only
.\install.ps1   # idempotent — skips done steps, upgrades pip packages
```

If `git pull` fails: tell the user "MemoryCollection has local changes preventing update. Stash, commit, or discard them, then re-run."

Proceed to §2.

---

## 2. Verification Gate (MANDATORY)

> The `install.ps1` script already ran `doctor` and `capabilities`. If the script completed without throwing, §2.1 is ✅. The Agent only needs to verify CDP and providers.

### 2.1 CDP Status

```powershell
Set-Location $MC_HOME
.\.venv\Scripts\python.exe -m memorycollection.cli cdp-status
```

| Output | Action |
|--------|--------|
| Reachable endpoint | ✅ |
| `Connection refused` | Start CDP Chrome → §3 |

### 2.2 Provider Logins

```powershell
.\.venv\Scripts\python.exe -m memorycollection.cli check-logins --provider chatgpt --provider gemini --provider deepseek --provider kimi
```

### 2.3 Gate Summary — the Agent MUST report:

```text
VERIFICATION:
[✅/❌] Installation (install.ps1 or inline)
[✅/❌] cdp-status reachable
[✅/❌] chatgpt=<s> gemini=<s> deepseek=<s> kimi=<s>
```

**Do NOT tell the user "done" until ALL are ✅.**

---

## 3. CDP Browser Setup

> **IMPORTANT — Why you may need to re-login:**
> 
> By default, CDP Chrome opens with a **dedicated debug profile** at `$MC_HOME\runtime\debug-chrome-profile`. This is a clean, isolated profile — it does NOT carry over cookies, saved logins, or session data from your normal Chrome browsing. This is intentional: CDP debugging is sandboxed from your personal browsing to prevent interference.
> 
> **Consequence:** the first time you open CDP Chrome (or when `$MC_HOME` changes), all LLM web apps will show as **logged out**. You must log into each provider once inside this CDP Chrome window. After that, the debug profile persists your login sessions across restarts — as long as you keep the same `$MC_HOME`.
> 
> **Alternative:** if you want to reuse your existing Chrome logins and avoid re-authentication, use `-UseDefaultProfile`. WARNING: this uses your main Chrome profile, which means:
> - You CANNOT have normal Chrome open at the same time (profile lock conflict)
> - CDP operations use your real, authenticated browsing session — be cautious

```powershell
Set-Location $MC_HOME

# Standard: dedicated debug profile (recommended — isolates CDP from personal browsing)
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1 -Urls @(
    "https://chatgpt.com/",
    "https://gemini.google.com/app",
    "https://chat.deepseek.com/",
    "https://www.kimi.com/"
)

# If Chrome is at a non-default path:
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1 -ChromePath "<path>" -Urls @(...)

# To reuse existing logins (default Chrome profile):
.\skills\memorycollection-skill\scripts\start_debug_chrome.ps1 -UseDefaultProfile -Urls @(...)
```

Verify the endpoint is reachable:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:9222/json/version"
```

---

## 4. USER_ACTION_REQUIRED Protocol

When blocked by login, CAPTCHA, MFA, or account selection, send this exact format:

```text
USER_ACTION_REQUIRED
Provider: <name>
What to do: <log in / solve CAPTCHA / approve MFA / select account>
Why: provider trust checks must be completed by the human
How to continue: reply "done" after completing the action
```

Never ask for passwords, tokens, or MFA codes in chat.

---

## 5. External App Linking (Optional)

Only if the user wants Notion / GitHub memory extraction.

| App | Env Key | Setup Guide |
|-----|---------|-------------|
| Notion | `NOTION_API_TOKEN` | [linked_apps/notion.md](linked_apps/notion.md) |
| GitHub | `GITHUB_PERSONAL_ACCESS_TOKEN` | [linked_apps/github.md](linked_apps/github.md) |

Guide the user: "Add `<ENV_KEY>=<your_token>` to the `local.env` file at `$MC_HOME\local.env`."

Verify the link:

```powershell
Set-Location $MC_HOME
.\.venv\Scripts\python.exe -m memorycollection.cli probe-integration --connector <connector>
```

Expected: `status=authenticated, auth_account_name=<name>`.

---

## 6. First-Run Smoke Test

```powershell
Set-Location $MC_HOME
.\.venv\Scripts\python.exe -m memorycollection.cli migrate-fresh --store data\memory_store.json --source-provider chatgpt --target-provider gemini --raw-dir runtime\agent_runs --transport cdp
```

Watch for `progress_step=N/8`. If a target fails, use the printed `resume_hint=inject target=<provider>` command — **never re-extract the source just to retry one failed target.**

---

## 7. After Install: Runtime Skill

MemoryCollection is now installed. The Agent should load the runtime skill for day-to-day operations:

```
Read skills/memorycollection-skill/SKILL.md for web LLM migration and external app memory workflows.
```

Key runtime commands:

```powershell
python -m memorycollection.cli migrate-fresh --store data\memory_store.json --source-provider <src> --target-provider <tgt> --raw-dir runtime\agent_runs --transport cdp
python -m memorycollection.cli collect-memory --connector notion --query <topic> --save
python -m memorycollection.cli collect-memory --connector github --query <topic> --save
python -m memorycollection.cli memory-records --store data\memory_store.json
```

---

## 8. Troubleshooting

| Symptom | Root cause | Action |
|---------|------------|--------|
| `gbk codec can't encode` | Windows GBK console | `$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new()` or use `--output-file` |
| `pip install` fails | Missing C++ compiler | `pip install --upgrade pip setuptools wheel` then retry |
| CDP `Connection refused` | Chrome not started or wrong port | Start Chrome (§3), verify `http://127.0.0.1:9222/json/version` |
| `no_tab` for a provider | Provider page not open in CDP browser | `cdp-open --provider <provider>` |
| `login_required` | Session expired or not logged in | `USER_ACTION_REQUIRED` (§4) |
| `element not found` during migrate | Provider updated their UI | Check for newer MC version. Fall back to manual capture for that provider. |
| `venv creation failed` | venv module missing (Debian/Ubuntu) | `apt install python3.11-venv` |
| `git pull` merge conflict | Local file edits | User must stash, discard, or commit |
| install.ps1 exits with [WARN] | Non-fatal issue (e.g., OpenCLI absent) | Review the specific warning. `OpenCLI.*required=false` is safe to ignore. |
| install.ps1 exits with [FATAL] | Hard failure | Read the [FATAL] message. Fix and re-run (script is idempotent). |
| All providers show `logged_out` after CDP Chrome starts | Dedicated debug profile — no cookies from normal Chrome | This is expected behavior (§3). Log into each provider inside the CDP Chrome window. Or use `-UseDefaultProfile`. |

---

## 9. What NOT To Do

- ❌ Do NOT ask for passwords, tokens, MFA codes, or cookies.
- ❌ Do NOT skip the verification gate (§2).
- ❌ Do NOT declare "done" without ALL §2 checks passing.
- ❌ Do NOT re-extract the source just to retry one failed target injection. Use `cdp-inject` with the saved `snapshot_id`.
- ❌ Do NOT run migration in the user's active chat. Always open a new chat.
- ❌ Do NOT bypass CAPTCHA, MFA, or provider trust checks.
- ❌ Do NOT install globally (`pip install` without `-e`). Always use project-local `.venv`.
- ❌ Do NOT mix PowerShell syntax in Bash or vice versa.
- ❌ Do NOT assume the Agent's working directory persists between code blocks. Every block starts with `Set-Location`.

---

## 10. Final Handoff

```text
MemoryCollection is installed and verified on this machine.

- Location: $MC_HOME
- Python:   .venv\Scripts\python.exe
- CDP:      http://127.0.0.1:9222
- Ready providers: <list>
- Memory store: data\memory_store.json

Next steps:
1. Memory Library UI: python -m uvicorn memorycollection.app:app --host 127.0.0.1 --port 8766
   Then open http://127.0.0.1:8766/
2. Run a migration: python -m memorycollection.cli migrate-fresh --store data\memory_store.json --source-provider chatgpt --target-provider gemini --raw-dir runtime\agent_runs --transport cdp
3. Collect external memories: python -m memorycollection.cli collect-integration --connector github --query <topic> --save
4. Read the runtime skill: skills\memorycollection-skill\SKILL.md

Provider logins stay in the visible Chrome browser profile. MemoryCollection does not store passwords.
```

---

## 11. Shadow Integration

When bundled as a Shadow internal skill:

1. Shadow embeds this file via `go:embed` and registers it as the `memorycollection-install` skill.
2. The `install.ps1` script auto-detects Shadow-bundled paths (`~/.shadow/bundled/memorycollection/`).
3. All `python -m memorycollection.cli` commands work from the bundled directory.
4. To bridge MC ↔ Shadow memory: set `MEMORY_ARCHITECTURE_BACKEND=shadow`, `MEMORY_ARCHITECTURE_ENDPOINT=http://127.0.0.1:7878` in `local.env`.

---

## 12. Reference

- Repository: https://github.com/riderdecade/MemoryCollection
- Runtime skill (in-repo): `skills/memorycollection-skill/SKILL.md`
- CLI: `python -m memorycollection.cli`
- Minimum Python: 3.11
