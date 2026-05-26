#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$ROOT"

VENV_PY="$($SCRIPT_DIR/setup_env.sh)"
echo "Starting MemoryCollector at http://127.0.0.1:8766" >&2
exec "$VENV_PY" -m uvicorn memorycollector.app:app --host 127.0.0.1 --port 8766 --reload