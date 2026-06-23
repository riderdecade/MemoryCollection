#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$ROOT"

VENV_PY="$($SCRIPT_DIR/setup_env.sh)"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
echo "Starting MemoryCollection at http://127.0.0.1:8766" >&2
exec "$VENV_PY" -m uvicorn memorycollection.app:app --host 127.0.0.1 --port 8766 --reload
