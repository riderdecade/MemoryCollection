#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
RUNTIME_DIR="$ROOT/runtime"
DATA_DIR="$ROOT/data"
VENV_PY="$ROOT/.venv/bin/python"

mkdir -p "$RUNTIME_DIR" "$DATA_DIR"

if [ ! -x "$VENV_PY" ]; then
  echo "Creating local virtual environment..." >&2
  python3 -m venv "$ROOT/.venv"
fi

echo "Installing MemoryCollection dependencies..." >&2
"$VENV_PY" -m pip install --upgrade pip >&2
"$VENV_PY" -m pip install -e ".[dev]" >&2
"$VENV_PY" -m playwright install chromium >&2

printf '%s\n' "$VENV_PY"