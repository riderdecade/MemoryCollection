from __future__ import annotations

from collections.abc import MutableMapping
from pathlib import Path
import os

from memorycollector.environment import local_env as _canonical


CANONICAL_MODULE = "memorycollector.environment.local_env"
PROJECT_ROOT = _canonical.PROJECT_ROOT
DEFAULT_LOCAL_ENV_PATH = _canonical.DEFAULT_LOCAL_ENV_PATH


def load_local_env(
    *,
    path: str | Path | None = None,
    environ: MutableMapping[str, str] | None = None,
    override: bool = False,
) -> dict[str, str]:
    env_path = Path(path) if path is not None else DEFAULT_LOCAL_ENV_PATH
    return _canonical.load_local_env(path=env_path, environ=environ if environ is not None else os.environ, override=override)


def _parse_env_line(raw_line: str) -> tuple[str, str] | None:
    return _canonical._parse_env_line(raw_line)
