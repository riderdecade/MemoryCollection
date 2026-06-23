#!/usr/bin/env bash
set -eo pipefail

PORT=9222
PROFILE_DIR=""
USE_DEFAULT_PROFILE=false
CHROME_PATH=""
URLS=()

SCRIPT_DIR_EARLY="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT_EARLY="$(cd "$SCRIPT_DIR_EARLY/../../.." && pwd)"
VENV_PY="$REPO_ROOT_EARLY/.venv/bin/python"

DEFAULT_CHROME=""
DEFAULT_USER_PROFILE=""
if [ -x "$VENV_PY" ]; then
  while IFS='=' read -r key value; do
    case "$key" in
      path) DEFAULT_CHROME="$value" ;;
      profile) DEFAULT_USER_PROFILE="${value/#\~/$HOME}" ;;
    esac
  done < <("$VENV_PY" -m memorycollection.cli find-browser 2>/dev/null || true)
fi

if [ -z "$DEFAULT_CHROME" ]; then
  case "$(uname -s)" in
    Darwin)
      DEFAULT_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
      DEFAULT_USER_PROFILE="$HOME/Library/Application Support/Google/Chrome"
      ;;
    Linux)
      for candidate in /usr/bin/google-chrome /usr/bin/google-chrome-stable /usr/bin/chromium /usr/bin/chromium-browser /usr/bin/microsoft-edge /usr/bin/brave-browser; do
        if [ -x "$candidate" ]; then DEFAULT_CHROME="$candidate"; break; fi
      done
      DEFAULT_USER_PROFILE="$HOME/.config/google-chrome"
      ;;
    *)
      echo "Unsupported OS: $(uname -s). Use start_debug_chrome.ps1 on Windows." >&2
      exit 1
      ;;
  esac
fi

usage() {
  cat <<EOF
Usage: $0 [options] [URL...]

Options:
  --chrome-path PATH       Path to a Chromium-family browser binary
  --port N                 Remote debugging port (default: 9222)
  --profile-dir DIR        User data dir (default: <repo>/runtime/debug-chrome-profile)
  --use-default-profile    Use the OS-wide browser profile instead of an isolated one
  -h, --help               Show this help
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --chrome-path) CHROME_PATH="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --profile-dir) PROFILE_DIR="$2"; shift 2 ;;
    --use-default-profile) USE_DEFAULT_PROFILE=true; shift ;;
    -h|--help) usage; exit 0 ;;
    --) shift; while [ $# -gt 0 ]; do URLS+=("$1"); shift; done ;;
    -*) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
    *) URLS+=("$1"); shift ;;
  esac
done

if [ -z "$CHROME_PATH" ]; then
  CHROME_PATH="$DEFAULT_CHROME"
fi
if [ -z "$CHROME_PATH" ] || [ ! -x "$CHROME_PATH" ]; then
  echo "Chromium-family browser not found at: ${CHROME_PATH:-<auto-detect failed>}" >&2
  echo "Pass --chrome-path /path/to/browser to override." >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
if [ "$USE_DEFAULT_PROFILE" = "true" ]; then
  PROFILE_DIR="$DEFAULT_USER_PROFILE"
elif [ -z "$PROFILE_DIR" ]; then
  PROFILE_DIR="$REPO_ROOT/runtime/debug-chrome-profile"
fi
mkdir -p "$PROFILE_DIR"

if [ ${#URLS[@]} -eq 0 ]; then
  URLS=("about:blank")
fi

CHROME_ARGS=(
  "--remote-debugging-port=$PORT"
  "--user-data-dir=$PROFILE_DIR"
  "--no-first-run"
  "--new-window"
)
if [ "$USE_DEFAULT_PROFILE" = "true" ]; then
  CHROME_ARGS+=("--profile-directory=Default")
fi
CHROME_ARGS+=("${URLS[@]}")

"$CHROME_PATH" "${CHROME_ARGS[@]}" >/dev/null 2>&1 &
disown

VERSION_URL="http://127.0.0.1:$PORT/json/version"
for _ in $(seq 1 30); do
  sleep 0.5
  if response="$(curl -sf --max-time 2 "$VERSION_URL")"; then
    echo "CDP ready: $VERSION_URL"
    echo "$response"
    exit 0
  fi
done

echo "Browser started, but CDP did not become ready at $VERSION_URL" >&2
exit 1