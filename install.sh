#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# MemoryCollection — one-shot installer for macOS / Linux (idempotent)
#
# Detects or clones the MemoryCollection repository, creates a Python 3.11+
# virtual environment, installs all dependencies, downloads the Playwright
# Chromium browser, creates the local.env template, and ensures runtime
# directories exist.
#
# Safe to re-run. Already-completed steps are skipped.
#
# Exit codes (for agent programmatic routing):
#   0   Success
#   10  No Python 3.11+ found
#   11  venv creation failed
#   20  pip install failed
#   30  CLI not functional after install
#   40  git clone failed
#
# Usage:
#   ./install.sh                           # auto-detect repo root, install
#   ./install.sh --mc-home ~/tools/mc      # custom location
#   ./install.sh --python python3.12       # custom Python
#   ./install.sh --skip-playwright         # save ~150 MB
#   ./install.sh --only-verify             # health check only
#   ./install.sh --help                    # show help
#
# Bootstrap from nothing:
#   curl -fsSL https://raw.githubusercontent.com/riderdecade/MemoryCollection/main/install.sh | bash
# ─────────────────────────────────────────────────────────────────────────────

set -euo pipefail

# ── Exit codes (agent-parseable) ────────────────────────────────────────────
readonly EXIT_OK=0
readonly EXIT_NO_PYTHON=10
readonly EXIT_VENV_FAILED=11
readonly EXIT_PIP_FAILED=20
readonly EXIT_CLI_BROKEN=30
readonly EXIT_CLONE_FAILED=40

# ── State ───────────────────────────────────────────────────────────────────
MC_HOME=""
PYTHON_CMD=""
SKIP_PLAYWRIGHT=false
ONLY_VERIFY=false
WARNING_COUNT=0

# ── Helpers ─────────────────────────────────────────────────────────────────
# ALL diagnostic output goes to stderr (>2). stdout is reserved for return values
# consumed by command substitution (e.g. VENV_PYTHON="$(_ensure_venv)").

_step()  { printf '\n\033[36m==> %s\033[0m\n' "$*" >&2; }
_ok()    { printf '    \033[32m[OK]\033[0m    %s\n' "$*" >&2; }
_skip()  { printf '    \033[90m[SKIP]\033[0m  %s\n' "$*" >&2; }
_warn()  { printf '    \033[33m[WARN]\033[0m  %s\n' "$*" >&2; WARNING_COUNT=$((WARNING_COUNT + 1)); }
_fatal() { local code="${2:-1}"; printf '\n\033[31m[FATAL] %s\033[0m\n' "$1" >&2; exit "$code"; }

_usage() {
  cat <<'EOF'
Usage: ./install.sh [options]

Options:
  --mc-home PATH          Target directory (default: auto-detect, then $HOME/MemoryCollection)
  --python CMD            Python command (default: auto-detect 3.11+)
  --skip-playwright       Skip Playwright Chromium download (~150 MB)
  --only-verify           Only run verification checks, skip install
  -h, --help              Show this help
EOF
}

# ── CLI parsing ─────────────────────────────────────────────────────────────

while [ $# -gt 0 ]; do
  case "$1" in
    --mc-home)          MC_HOME="$2"; shift 2 ;;
    --python)           PYTHON_CMD="$2"; shift 2 ;;
    --skip-playwright)  SKIP_PLAYWRIGHT=true; shift ;;
    --only-verify)      ONLY_VERIFY=true; shift ;;
    -h|--help)          _usage; exit 0 ;;
    *)                  echo "Unknown option: $1" >&2; _usage >&2; exit 2 ;;
  esac
done

# ── Find repo root ──────────────────────────────────────────────────────────

_find_repo_root() {
  # Search upward from script location (or cwd if piped) for pyproject.toml.
  # Returns path on stdout (the ONLY intentional stdout emission in this script).
  local dir
  dir="${BASH_SOURCE[0]:-$PWD}"
  if [ -f "$dir" ]; then
    dir="$(cd "$(dirname "$dir")" && pwd)"
  else
    dir="$PWD"
  fi

  while [ -n "$dir" ]; do
    local candidate="$dir/pyproject.toml"
    if [ -f "$candidate" ] && grep -q "memorycollection" "$candidate" 2>/dev/null; then
      echo "$dir"
      return 0
    fi
    local parent
    parent="$(dirname "$dir")"
    [ "$parent" = "$dir" ] && break
    dir="$parent"
  done
  return 1
}

_find_mc_home() {
  if [ -n "$MC_HOME" ]; then
    _ok "Using explicit MC_HOME: $MC_HOME"
    return
  fi

  local found
  found="$(_find_repo_root)" || true
  if [ -n "$found" ]; then
    MC_HOME="$found"
    _ok "Found MemoryCollection repo: $MC_HOME"
    return
  fi

  local shadow_bundled="$HOME/.shadow/bundled/memorycollection"
  if [ -d "$shadow_bundled" ]; then
    MC_HOME="$shadow_bundled"
    _ok "Found Shadow-bundled MemoryCollection: $MC_HOME"
    return
  fi

  MC_HOME="$HOME/MemoryCollection"
  _ok "Using default location: $MC_HOME"
}

# ── Clone if needed ─────────────────────────────────────────────────────────

_ensure_cloned() {
  if [ -d "$MC_HOME/.git" ]; then
    _step "Repository check"
    local branch remote
    branch="$(cd "$MC_HOME" && git branch --show-current 2>/dev/null || true)"
    remote="$(cd "$MC_HOME" && git remote get-url origin 2>/dev/null || true)"
    _ok "Repository present — branch=${branch:-?}, remote=${remote:-?}"
    return
  fi

  _step "Cloning MemoryCollection"
  local parent
  parent="$(dirname "$MC_HOME")"
  mkdir -p "$parent"

  # Try HTTPS first (public repo), fall back to SSH if key available,
  # then gh CLI, then manual.
  local clone_ok=false
  if GIT_TERMINAL_PROMPT=0 git clone --depth 1 \
       https://github.com/riderdecade/MemoryCollection.git "$MC_HOME" 2>/dev/null; then
    clone_ok=true
  elif ssh -T -o StrictHostKeyChecking=no -o ConnectTimeout=5 git@github.com 2>&1 | grep -qiE 'successfully authenticated|You.ve successfully'; then
    _ok "SSH key detected — retrying with SSH URL"
    GIT_TERMINAL_PROMPT=0 git clone --depth 1 \
        git@github.com:riderdecade/MemoryCollection.git "$MC_HOME" 2>/dev/null && clone_ok=true
  elif command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
    _ok "gh CLI authenticated — using gh repo clone"
    gh repo clone riderdecade/MemoryCollection "$MC_HOME" -- --depth 1 2>/dev/null && clone_ok=true
  fi

  if [ "$clone_ok" = false ]; then
    _fatal "git clone failed. The repo may be private. Clone it manually to $MC_HOME, then re-run install.sh." "$EXIT_CLONE_FAILED"
  fi
  _ok "Cloned to $MC_HOME"
}

# ── Find Python 3.11+ ──────────────────────────────────────────────────────
# Uses python -c to get major.minor — no grep, no sed, no platform regex issues.

_py_version() {
  "$1" -c 'import sys;print(f"{sys.version_info.major}.{sys.version_info.minor}")' 2>/dev/null || echo "0.0"
}

_find_python() {
  if [ -n "$PYTHON_CMD" ]; then
    if "$PYTHON_CMD" --version >/dev/null 2>&1; then
      local v; v="$("$PYTHON_CMD" --version 2>&1)"
      _ok "Using specified Python: $PYTHON_CMD ($v)"
      return
    fi
    _fatal "Specified Python '$PYTHON_CMD' not functional" "$EXIT_NO_PYTHON"
  fi

  for cmd in python3.11 python3.12 python3.13 python3; do
    if command -v "$cmd" >/dev/null 2>&1; then
      local ver
      ver="$(_py_version "$cmd")"
      local major="${ver%%.*}"
      local minor="${ver#*.}"
      if [ "${major:-0}" -ge 3 ] && [ "${minor:-0}" -ge 11 ]; then
        PYTHON_CMD="$cmd"
        _ok "Using $PYTHON_CMD ($("$PYTHON_CMD" --version 2>&1))"
        return
      fi
    fi
  done
  _fatal "No Python 3.11+ found. Install from https://www.python.org/downloads/ or 'brew install python@3.11' on macOS." "$EXIT_NO_PYTHON"
}

# ── Create / verify venv ────────────────────────────────────────────────────

_ensure_venv() {
  local venv_python="$MC_HOME/.venv/bin/python"
  local marker="$MC_HOME/.venv/.mc_install_ok"

  # Recreate if marker missing (covers half-failure states where .venv exists
  # but packages never installed)
  if [ -x "$venv_python" ] && [ -f "$marker" ]; then
    local v; v="$("$venv_python" --version 2>&1)" || true
    _ok ".venv present and functional ($v)"
    echo "$venv_python"
    return
  fi

  if [ -x "$venv_python" ] && [ ! -f "$marker" ]; then
    _warn ".venv exists but may be incomplete (no install marker) — recreating"
    rm -rf "$MC_HOME/.venv"
  fi

  _step "Creating virtual environment"
  (cd "$MC_HOME" && "$PYTHON_CMD" -m venv .venv)
  if [ ! -x "$venv_python" ]; then
    _fatal "venv created but python not found at $venv_python" "$EXIT_VENV_FAILED"
  fi
  _ok ".venv created"
  echo "$venv_python"
}

# ── Pip install ─────────────────────────────────────────────────────────────

_invoke_pip_install() {
  local venv_python="$1"

  _step "Installing Python dependencies"
  (cd "$MC_HOME" && "$venv_python" -m pip install --upgrade pip >/dev/null 2>&1) \
    && _ok "pip upgraded" \
    || _warn "pip upgrade had non-zero exit; continuing"

  if (cd "$MC_HOME" && "$venv_python" -m pip install -e ".[dev]" 2>&1 >&2); then
    _ok "memorycollection installed (editable + dev deps)"
  else
    _fatal "pip install failed. Check the errors above." "$EXIT_PIP_FAILED"
  fi

  # Write install-complete marker so _ensure_venv can trust this .venv on re-run
  touch "$MC_HOME/.venv/.mc_install_ok"
}

# ── Playwright Chromium ─────────────────────────────────────────────────────

_invoke_playwright_install() {
  local venv_python="$1"

  if [ "$SKIP_PLAYWRIGHT" = true ]; then
    _skip "Playwright Chromium (--skip-playwright flag)"
    return
  fi

  _step "Installing Playwright Chromium (~150 MB)"
  if (cd "$MC_HOME" && "$venv_python" -m playwright install chromium >/dev/null 2>&1); then
    _ok "Playwright Chromium installed"
  else
    _warn "Playwright chromium install had non-zero exit — CDP-attached Chrome may still work"
  fi
}

# ── Runtime directories ─────────────────────────────────────────────────────

_create_runtime_dirs() {
  _step "Ensuring runtime directories"
  local d
  for d in "runtime/agent_runs" "data"; do
    local path="$MC_HOME/$d"
    if [ -d "$path" ]; then
      _skip "Exists: $path"
    else
      mkdir -p "$path"
      _ok "Created: $path"
    fi
  done
}

# ── local.env template ──────────────────────────────────────────────────────

_create_local_env() {
  local env_path="$MC_HOME/local.env"
  local example_path="$MC_HOME/local.env.example"

  if [ -f "$env_path" ]; then
    _ok "local.env already present"
    return
  fi

  if [ -f "$example_path" ]; then
    cp "$example_path" "$env_path"
    _ok "local.env created from local.env.example"
  else
    _warn "local.env.example not found — creating empty local.env"
    cat > "$env_path" <<'ENVEOF'
# MemoryCollection local environment — git-ignored, never commit.
# Add integration API tokens here:
#   NOTION_API_TOKEN=secret_...
#   GITHUB_PERSONAL_ACCESS_TOKEN=ghp_...
#   MEMORY_ARCHITECTURE_BACKEND=hms
#   MEMORY_ARCHITECTURE_ENDPOINT=http://127.0.0.1:9777
ENVEOF
  fi
}

# ── Verification ────────────────────────────────────────────────────────────

_invoke_verify() {
  local venv_python="$1"

  _step "Verification"

  # CLI importable
  if (cd "$MC_HOME" && "$venv_python" -m memorycollection.cli --help >/dev/null 2>&1); then
    _ok "memorycollection.cli is importable"
  else
    _fatal "memorycollection.cli is not functional. Check pip install output." "$EXIT_CLI_BROKEN"
  fi

  # Doctor (run with NO_PROXY to prevent HTTPS_PROXY from hijacking localhost CDP check)
  echo "    Running doctor..." >&2
  local doctor_exit=0
  (cd "$MC_HOME" && NO_PROXY="${NO_PROXY:-},127.0.0.1,localhost" \
    "$venv_python" -m memorycollection.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs 2>&1) || doctor_exit=$?
  if [ "$doctor_exit" -eq 0 ]; then
    _ok "doctor passed"
  else
    _warn "doctor exit code = $doctor_exit (OpenCLI absence is non-fatal)"
  fi

  # Capabilities
  echo "    Checking capabilities..." >&2
  local cap_output
  cap_output="$(cd "$MC_HOME" && NO_PROXY="${NO_PROXY:-},127.0.0.1,localhost" \
    "$venv_python" -m memorycollection.cli capabilities 2>&1)" || true
  if echo "$cap_output" | grep -q "web_llm_migration"; then
    _ok "capabilities reports web_llm_migration"
  else
    _warn "capabilities check incomplete"
  fi

  # Summary (goes to stderr too — consistent)
  printf '\n\033[36m==================================================\033[0m\n' >&2
  if [ "$WARNING_COUNT" -gt 0 ]; then
    printf '\033[33mInstallation complete with %d warnings.\033[0m\n' "$WARNING_COUNT" >&2
    printf 'Review [WARN] messages above. Most are non-fatal.\n' >&2
  else
    printf '\033[32mMemoryCollection installed successfully!\033[0m\n' >&2
  fi
  printf 'Location: %s\n' "$MC_HOME" >&2
  printf 'Python:   %s\n' "$venv_python" >&2
  printf '\nNext steps:\n' >&2
  printf '  1. Start CDP Chrome: ./skills/memorycollection-skill/scripts/start_debug_chrome.sh\n' >&2
  printf '  2. Verify CDP:       %s -m memorycollection.cli cdp-status\n' "$venv_python" >&2
  printf '  3. Check providers:  %s -m memorycollection.cli check-logins --provider chatgpt --provider gemini\n' "$venv_python" >&2
  printf '  4. Run a migration:  %s -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider chatgpt --target-provider gemini --raw-dir runtime/agent_runs --transport cdp\n' "$venv_python" >&2
  printf '\033[36m==================================================\033[0m\n\n' >&2

  # Also print status line to stdout for programmatic parsing by agent
  if [ "$WARNING_COUNT" -eq 0 ]; then
    echo "STATUS:OK"
  else
    echo "STATUS:OK_WARNINGS=$WARNING_COUNT"
  fi
}

# ── Main ────────────────────────────────────────────────────────────────────

_main() {
  local started_epoch
  started_epoch=$(date +%s 2>/dev/null || echo 0)
  printf '\033[35mMemoryCollection Installer v2\033[0m\n' >&2
  printf 'Started at: %s\n\n' "$(date '+%Y-%m-%d %H:%M:%S' 2>/dev/null || true)" >&2

  _find_mc_home

  if [ "$ONLY_VERIFY" = true ]; then
    _step "Verify-only mode — skipping installation steps"
    _find_python
    local vp="$MC_HOME/.venv/bin/python"
    if [ ! -x "$vp" ]; then
      _fatal ".venv not found at $vp. Run without --only-verify first." "$EXIT_VENV_FAILED"
    fi
    _invoke_verify "$vp"
    exit 0
  fi

  _ensure_cloned
  _find_python
  local VENV_PYTHON
  VENV_PYTHON="$(_ensure_venv)"
  _invoke_pip_install "$VENV_PYTHON"
  _invoke_playwright_install "$VENV_PYTHON"
  _create_runtime_dirs
  _create_local_env
  _invoke_verify "$VENV_PYTHON"

  local elapsed
  elapsed=$(( $(date +%s 2>/dev/null || echo 0) - started_epoch ))
  printf '\033[90mTotal time: %ss\033[0m\n' "$elapsed" >&2
}

_main
