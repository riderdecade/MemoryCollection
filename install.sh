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
# Usage:
#   ./install.sh                           # auto-detect repo root, install
#   ./install.sh --mc-home ~/tools/mc      # custom location
#   ./install.sh --python python3.12      # custom Python
#   ./install.sh --skip-playwright         # save ~150 MB
#   ./install.sh --only-verify             # health check only
#   ./install.sh --help                    # show help
#
# Bootstrap from nothing:
#   curl -fsSL https://raw.githubusercontent.com/riderdecade/MemoryCollection/main/install.sh | bash
# ─────────────────────────────────────────────────────────────────────────────

set -euo pipefail

# ── State ───────────────────────────────────────────────────────────────────

MC_HOME=""
PYTHON_CMD=""
SKIP_PLAYWRIGHT=false
ONLY_VERIFY=false
WARNING_COUNT=0

# ── Helpers ─────────────────────────────────────────────────────────────────

_step()  { printf '\n\033[36m==> %s\033[0m\n' "$*"; }
_ok()    { printf '    \033[32m[OK]\033[0m    %s\n' "$*"; }
_skip()  { printf '    \033[90m[SKIP]\033[0m  %s\n' "$*"; }
_warn()  { printf '    \033[33m[WARN]\033[0m  %s\n' "$*"; WARNING_COUNT=$((WARNING_COUNT + 1)); }
_fatal() { printf '\n\033[31m[FATAL] %s\033[0m\n' "$*"; exit 1; }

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
  # Search upward from script location (or cwd if piped) for pyproject.toml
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
  git clone https://github.com/riderdecade/MemoryCollection.git "$MC_HOME"
  _ok "Cloned to $MC_HOME"
}

# ── Find Python 3.11+ ──────────────────────────────────────────────────────

_find_python() {
  if [ -n "$PYTHON_CMD" ]; then
    if "$PYTHON_CMD" --version >/dev/null 2>&1; then
      local v; v="$("$PYTHON_CMD" --version 2>&1)"
      _ok "Using specified Python: $PYTHON_CMD ($v)"
      return
    fi
    _fatal "Specified Python '$PYTHON_CMD' not functional"
  fi

  # Try in order: specific 3.11+, then generic python3
  for cmd in python3.11 python3.12 python3.13 python3; do
    if command -v "$cmd" >/dev/null 2>&1; then
      local v major minor
      v="$("$cmd" --version 2>&1)" || continue
      # Extract version: "Python 3.11.9" → major=3, minor=11
      major=$(echo "$v" | sed -n 's/.* \([0-9]\+\)\.\([0-9]\+\).*/\1/p')
      minor=$(echo "$v" | sed -n 's/.* \([0-9]\+\)\.\([0-9]\+\).*/\2/p')
      if [ "${major:-0}" -ge 3 ] && [ "${minor:-0}" -ge 11 ]; then
        PYTHON_CMD="$cmd"
        _ok "Using $PYTHON_CMD ($v)"
        return
      fi
    fi
  done
  _fatal "No Python 3.11+ found. Install from https://www.python.org/downloads/ or 'brew install python@3.11' on macOS."
}

# ── Create / verify venv ────────────────────────────────────────────────────

_ensure_venv() {
  local venv_python="$MC_HOME/.venv/bin/python"

  if [ -x "$venv_python" ]; then
    local v; v="$("$venv_python" --version 2>&1)" || true
    if [ -n "$v" ]; then
      _ok ".venv present and functional ($v)"
      echo "$venv_python"
      return
    fi
    _warn ".venv found but broken — recreating"
    rm -rf "$MC_HOME/.venv"
  fi

  _step "Creating virtual environment"
  (cd "$MC_HOME" && "$PYTHON_CMD" -m venv .venv)
  if [ ! -x "$venv_python" ]; then
    _fatal "venv created but python not found at $venv_python"
  fi
  _ok ".venv created"
  echo "$venv_python"
}

# ── Pip install ─────────────────────────────────────────────────────────────

_invoke_pip_install() {
  local venv_python="$1"

  _step "Installing Python dependencies"
  (cd "$MC_HOME" && "$venv_python" -m pip install --upgrade pip >/dev/null 2>&1) && _ok "pip upgraded" || _warn "pip upgrade had non-zero exit; continuing"

  if (cd "$MC_HOME" && "$venv_python" -m pip install -e ".[dev]" 2>&1); then
    _ok "memorycollection installed (editable + dev deps)"
  else
    _fatal "pip install failed. Check the errors above."
  fi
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
    cat > "$env_path" <<'EOF'
# MemoryCollection local environment — git-ignored, never commit.
# Add integration API tokens here:
#   NOTION_API_TOKEN=secret_...
#   GITHUB_PERSONAL_ACCESS_TOKEN=ghp_...
#   MEMORY_ARCHITECTURE_BACKEND=hms
#   MEMORY_ARCHITECTURE_ENDPOINT=http://127.0.0.1:9777
EOF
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
    _fatal "memorycollection.cli is not functional. Check pip install output."
  fi

  # Doctor
  echo "    Running doctor..."
  local doctor_exit=0
  (cd "$MC_HOME" && "$venv_python" -m memorycollection.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs 2>&1) || doctor_exit=$?
  if [ "$doctor_exit" -eq 0 ]; then
    _ok "doctor passed"
  else
    _warn "doctor exit code = $doctor_exit (OpenCLI absence is non-fatal)"
  fi

  # Capabilities
  echo "    Checking capabilities..."
  local cap_output
  cap_output="$(cd "$MC_HOME" && "$venv_python" -m memorycollection.cli capabilities 2>&1)" || true
  if echo "$cap_output" | grep -q "web_llm_migration"; then
    _ok "capabilities reports web_llm_migration"
  else
    _warn "capabilities check incomplete"
  fi

  # Summary
  printf '\n\033[36m==================================================\033[0m\n'
  if [ "$WARNING_COUNT" -gt 0 ]; then
    printf '\033[33mInstallation complete with %d warnings.\033[0m\n' "$WARNING_COUNT"
    printf 'Review [WARN] messages above. Most are non-fatal.\n'
  else
    printf '\033[32mMemoryCollection installed successfully!\033[0m\n'
  fi
  printf 'Location: %s\n' "$MC_HOME"
  printf 'Python:   %s\n' "$venv_python"
  printf '\nNext steps:\n'
  printf '  1. Start CDP Chrome: ./skills/memorycollection-skill/scripts/start_debug_chrome.sh\n'
  printf '  2. Verify CDP:       %s -m memorycollection.cli cdp-status\n' "$venv_python"
  printf '  3. Check providers:  %s -m memorycollection.cli check-logins --provider chatgpt --provider gemini\n' "$venv_python"
  printf '  4. Run a migration:  %s -m memorycollection.cli migrate-fresh --store data/memory_store.json --source-provider chatgpt --target-provider gemini --raw-dir runtime/agent_runs --transport cdp\n' "$venv_python"
  printf '\033[36m==================================================\033[0m\n\n'
}

# ── Main ────────────────────────────────────────────────────────────────────

_main() {
  local started_epoch
  started_epoch=$(date +%s 2>/dev/null || echo 0)
  printf '\033[35mMemoryCollection Installer v2\033[0m\n'
  printf 'Started at: %s\n\n' "$(date '+%Y-%m-%d %H:%M:%S' 2>/dev/null || true)"

  _find_mc_home

  if [ "$ONLY_VERIFY" = true ]; then
    _step "Verify-only mode — skipping installation steps"
    _find_python
    local vp="$MC_HOME/.venv/bin/python"
    if [ ! -x "$vp" ]; then
      _fatal ".venv not found at $vp. Run without --only-verify first."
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
  printf '\033[90mTotal time: %ss\033[0m\n' "$elapsed"
}

_main
