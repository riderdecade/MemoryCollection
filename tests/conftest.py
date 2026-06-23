from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolate_machine_local_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, request: pytest.FixtureRequest) -> None:
    if Path(str(request.node.fspath)).name == "test_local_env.py":
        return

    isolated_env_path = tmp_path / "missing-local.env"
    monkeypatch.setattr("memorycollection.environment.local_env.DEFAULT_LOCAL_ENV_PATH", isolated_env_path)
    monkeypatch.setattr("memorycollection.local_env.DEFAULT_LOCAL_ENV_PATH", isolated_env_path)

    for key in list(os.environ):
        if key.startswith("MEMORYCOLLECTION_") or key in {"GITHUB_PERSONAL_ACCESS_TOKEN", "NOTION_API_TOKEN"}:
            monkeypatch.delenv(key, raising=False)
