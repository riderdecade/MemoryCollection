from __future__ import annotations

from collections.abc import MutableMapping
from pathlib import Path
import os


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LOCAL_ENV_PATH = PROJECT_ROOT / "local.env"


def load_local_env(
    *,
    path: str | Path | None = None,
    environ: MutableMapping[str, str] | None = None,
    override: bool = False,
) -> dict[str, str]:
    target_environ = environ if environ is not None else os.environ
    env_path = Path(path) if path is not None else DEFAULT_LOCAL_ENV_PATH
    if not env_path.exists():
        return {}
    loaded_values: dict[str, str] = {}
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        parsed = _parse_env_line(raw_line)
        if parsed is None:
            continue
        key, value = parsed
        loaded_values[key] = value
        if override or key not in target_environ:
            target_environ[key] = value
    return loaded_values


def _parse_env_line(raw_line: str) -> tuple[str, str] | None:
    line = raw_line.strip()
    if not line or line.startswith("#"):
        return None
    if line.startswith("export "):
        line = line[len("export ") :].lstrip()
    key, separator, value = line.partition("=")
    if separator != "=":
        return None
    key = key.strip()
    if not key or any(character.isspace() for character in key):
        return None
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        value = value[1:-1]
    return key, value