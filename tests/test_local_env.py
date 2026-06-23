from __future__ import annotations

from pathlib import Path

from memorycollection.integrations.github import probe_github_account_connection
from memorycollection.integrations.mcp_client import StdioMcpToolClient, mcp_client_from_environment
from memorycollection.local_env import DEFAULT_LOCAL_ENV_PATH, PROJECT_ROOT, load_local_env


def test_default_local_env_path_points_to_repository_root():
    root = Path(__file__).resolve().parents[1]

    assert PROJECT_ROOT == root
    assert DEFAULT_LOCAL_ENV_PATH == root / "local.env"


def test_load_local_env_parses_file_and_preserves_existing_values(tmp_path):
    env_file = tmp_path / "local.env"
    env_file.write_text(
        "# local secrets\n"
        "export MEMORYCOLLECTION_MCP_GITHUB_COMMAND=npx --yes @modelcontextprotocol/server-github\n"
        "GITHUB_PERSONAL_ACCESS_TOKEN=\"from-file\"\n"
        "EMPTY_VALUE=\n",
        encoding="utf-8",
    )
    environ = {"GITHUB_PERSONAL_ACCESS_TOKEN": "from-process"}

    loaded = load_local_env(path=env_file, environ=environ)

    assert loaded["MEMORYCOLLECTION_MCP_GITHUB_COMMAND"] == "npx --yes @modelcontextprotocol/server-github"
    assert loaded["GITHUB_PERSONAL_ACCESS_TOKEN"] == "from-file"
    assert environ["MEMORYCOLLECTION_MCP_GITHUB_COMMAND"] == "npx --yes @modelcontextprotocol/server-github"
    assert environ["GITHUB_PERSONAL_ACCESS_TOKEN"] == "from-process"
    assert environ["EMPTY_VALUE"] == ""


def test_mcp_client_from_environment_reads_local_env_file(tmp_path, monkeypatch):
    env_file = tmp_path / "local.env"
    env_file.write_text(
        "MEMORYCOLLECTION_MCP_GITHUB_COMMAND=npx --yes @modelcontextprotocol/server-github\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("memorycollection.local_env.DEFAULT_LOCAL_ENV_PATH", env_file)
    monkeypatch.delenv("MEMORYCOLLECTION_MCP_GITHUB_COMMAND", raising=False)

    client = mcp_client_from_environment("github")

    assert isinstance(client, StdioMcpToolClient)
    assert client.command == ["npx", "--yes", "@modelcontextprotocol/server-github"]


def test_probe_github_account_connection_reads_token_from_local_env_file(tmp_path, monkeypatch):
    env_file = tmp_path / "local.env"
    env_file.write_text("GITHUB_PERSONAL_ACCESS_TOKEN=test-token\n", encoding="utf-8")
    monkeypatch.setattr("memorycollection.local_env.DEFAULT_LOCAL_ENV_PATH", env_file)
    monkeypatch.delenv("GITHUB_PERSONAL_ACCESS_TOKEN", raising=False)

    class FakeResponse:
        def __init__(self):
            self.headers = {"X-OAuth-Scopes": "repo, read:user"}

        def read(self) -> bytes:
            return b'{"login":"riderdecade","name":"Tao Qiang","html_url":"https://github.com/riderdecade"}'

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    def fake_urlopen(request, timeout):
        assert request.headers["Authorization"] == "Bearer test-token"
        return FakeResponse()

    result = probe_github_account_connection(urlopen_runner=fake_urlopen)

    assert result.authenticated is True
    assert result.account["login"] == "riderdecade"
    assert result.scopes == ("repo", "read:user")