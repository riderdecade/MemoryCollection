from __future__ import annotations

import json
import subprocess
from urllib import error

from memorycollection.integrations.diagnostics import probe_integration_connector
from memorycollection.integrations.github import GitHubAuthResult, probe_github_account_connection


def _tools_stdout(tool_names: list[str]) -> str:
    messages = [
        {"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2024-11-05", "capabilities": {}}},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "result": {"tools": [{"name": tool_name, "description": f"tool {tool_name}"} for tool_name in tool_names]},
        },
    ]
    return "\n".join(json.dumps(message) for message in messages)


def test_probe_integration_reports_not_configured_without_command_env():
    result = probe_integration_connector("gmail", environ={})

    assert result.connector_id == "gmail"
    assert result.status == "not_configured"
    assert result.configured is False
    assert result.compatible is False
    assert result.command_env == "MEMORYCOLLECTION_MCP_GMAIL_COMMAND"
    assert result.expected_tools == ("gmail.search_memory",)


def test_probe_integration_reports_google_oauth_configured_without_mcp_command():
    result = probe_integration_connector(
        "gmail",
        environ={
            "MEMORYCOLLECTION_GOOGLE_CLIENT_ID": "client-id",
            "MEMORYCOLLECTION_GOOGLE_CLIENT_SECRET": "client-secret",
            "MEMORYCOLLECTION_GOOGLE_REFRESH_TOKEN": "refresh-token",
        },
    )

    assert result.connector_id == "gmail"
    assert result.status == "google_oauth_configured"
    assert result.configured is True
    assert result.compatible is True
    assert result.server_reachable is False
    assert result.auth_status == "configured"
    assert result.auth_token_env == "MEMORYCOLLECTION_GOOGLE_REFRESH_TOKEN"


def test_probe_integration_reports_authenticated_notion_api_token(monkeypatch):
    class FakeNotionAuthResult:
        configured = True
        authenticated = True
        status = "authenticated"
        detail = "Authenticated with Notion API token."
        token_env = "NOTION_API_TOKEN"
        workspace_name = "Memory Workspace"
        workspace_id = "workspace-1"
        bot_name = "MemoryCollection"

    monkeypatch.setattr(
        "memorycollection.integrations.diagnostics.probe_notion_api_connection",
        lambda **kwargs: FakeNotionAuthResult(),
        raising=False,
    )

    result = probe_integration_connector("notion", environ={"NOTION_API_TOKEN": "secret-token"})

    assert result.connector_id == "notion"
    assert result.status == "authenticated"
    assert result.configured is True
    assert result.compatible is True
    assert result.server_reachable is False
    assert result.auth_status == "authenticated"
    assert result.auth_token_env == "NOTION_API_TOKEN"


def test_probe_integration_reports_compatible_for_matching_app_tool():
    def fake_runner(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, stdout=_tools_stdout(["gmail.search_memory"]), stderr="")

    result = probe_integration_connector(
        "gmail",
        environ={"MEMORYCOLLECTION_MCP_GMAIL_COMMAND": "npx --yes fake-gmail-mcp"},
        process_runner=fake_runner,
    )

    assert result.status == "compatible"
    assert result.configured is True
    assert result.server_reachable is True
    assert result.compatible is True
    assert result.available_tools == ("gmail.search_memory",)
    assert result.missing_tools == ()


def test_probe_integration_uses_process_environment_by_default(monkeypatch):
    def fake_runner(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, stdout=_tools_stdout(["gmail.search_memory"]), stderr="")

    monkeypatch.setenv("MEMORYCOLLECTION_MCP_GMAIL_COMMAND", "npx --yes fake-gmail-mcp")

    result = probe_integration_connector("gmail", process_runner=fake_runner)

    assert result.configured is True
    assert result.compatible is True


def test_probe_integration_resolves_windows_style_npx_command(monkeypatch):
    captured: dict[str, list[str]] = {}

    def fake_runner(command, **kwargs):
        captured["command"] = command
        return subprocess.CompletedProcess(command, 0, stdout=_tools_stdout(["gmail.search_memory"]), stderr="")

    monkeypatch.setenv("MEMORYCOLLECTION_MCP_GMAIL_COMMAND", "npx --yes fake-gmail-mcp")
    monkeypatch.setattr(
        "memorycollection.integrations.mcp_client.shutil.which",
        lambda executable: r"C:\Program Files\nodejs\npx.cmd" if executable == "npx" else None,
    )

    result = probe_integration_connector("gmail", process_runner=fake_runner)

    assert result.compatible is True
    assert captured["command"][0].endswith("npx.cmd")


def test_probe_integration_accepts_official_github_server_tools():
    def fake_runner(command, **kwargs):
        tool_names = [
            "search_repositories",
            "search_users",
            "list_commits",
            "search_issues",
        ]
        return subprocess.CompletedProcess(command, 0, stdout=_tools_stdout(tool_names), stderr="")

    result = probe_integration_connector(
        "github",
        environ={"MEMORYCOLLECTION_MCP_GITHUB_COMMAND": "npx --yes @modelcontextprotocol/server-github"},
        process_runner=fake_runner,
    )

    assert result.status == "compatible"
    assert result.configured is True
    assert result.server_reachable is True
    assert result.compatible is True
    assert result.expected_tools == ("search_users", "search_repositories", "list_commits", "search_issues")
    assert "search_repositories" in result.available_tools


def test_probe_integration_reports_authenticated_github_account(monkeypatch):
    def fake_runner(command, **kwargs):
        tool_names = [
            "search_repositories",
            "search_users",
            "list_commits",
            "search_issues",
        ]
        return subprocess.CompletedProcess(command, 0, stdout=_tools_stdout(tool_names), stderr="")

    monkeypatch.setattr(
        "memorycollection.integrations.diagnostics.probe_github_account_connection",
        lambda **kwargs: GitHubAuthResult(
            configured=True,
            authenticated=True,
            status="authenticated",
            detail="Authenticated as riderdecade.",
            token_env="GITHUB_PERSONAL_ACCESS_TOKEN",
            account={"login": "riderdecade", "name": "Tao Qiang", "html_url": "https://github.com/riderdecade"},
            scopes=("repo", "read:user"),
        ),
    )

    result = probe_integration_connector(
        "github",
        environ={
            "MEMORYCOLLECTION_MCP_GITHUB_COMMAND": "npx --yes @modelcontextprotocol/server-github",
            "GITHUB_PERSONAL_ACCESS_TOKEN": "test-token",
        },
        process_runner=fake_runner,
    )

    assert result.auth_status == "authenticated"
    assert result.auth_account_login == "riderdecade"
    assert result.auth_account_name == "Tao Qiang"
    assert result.auth_account_url == "https://github.com/riderdecade"
    assert result.auth_scopes == ("repo", "read:user")
    assert result.auth_token_env == "GITHUB_PERSONAL_ACCESS_TOKEN"


def test_probe_integration_forwards_timeout_to_github_auth_probe(monkeypatch):
    captured: dict[str, float] = {}

    def fake_github_probe(**kwargs):
        captured["timeout_seconds"] = kwargs["timeout_seconds"]
        return GitHubAuthResult(
            configured=True,
            authenticated=False,
            status="auth_error",
            detail="socket access denied",
            token_env="GITHUB_PERSONAL_ACCESS_TOKEN",
        )

    monkeypatch.setattr(
        "memorycollection.integrations.diagnostics.probe_github_account_connection",
        fake_github_probe,
    )

    result = probe_integration_connector(
        "github",
        environ={"GITHUB_PERSONAL_ACCESS_TOKEN": "test-token"},
        timeout_seconds=1.5,
    )

    assert captured["timeout_seconds"] == 1.5
    assert result.auth_status == "auth_error"


def test_probe_integration_skips_mcp_probe_when_github_auth_fails(monkeypatch):
    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("MCP subprocess should not start after GitHub auth_error")

    monkeypatch.setattr(
        "memorycollection.integrations.diagnostics.probe_github_account_connection",
        lambda **kwargs: GitHubAuthResult(
            configured=True,
            authenticated=False,
            status="auth_error",
            detail="socket access denied",
            token_env="GITHUB_PERSONAL_ACCESS_TOKEN",
        ),
    )

    result = probe_integration_connector(
        "github",
        environ={
            "GITHUB_PERSONAL_ACCESS_TOKEN": "test-token",
            "MEMORYCOLLECTION_MCP_GITHUB_COMMAND": "npx --yes @modelcontextprotocol/server-github",
        },
        process_runner=fail_if_called,
    )

    assert result.status == "auth_error"
    assert result.server_reachable is False
    assert result.auth_status == "auth_error"


def test_probe_github_account_connection_reports_url_errors_without_traceback():
    def fake_urlopen(*_args, **_kwargs):
        raise error.URLError(PermissionError("socket access denied"))

    result = probe_github_account_connection(
        environ={"GITHUB_PERSONAL_ACCESS_TOKEN": "test-token"},
        urlopen_runner=fake_urlopen,
    )

    assert result.configured is True
    assert result.authenticated is False
    assert result.status == "auth_error"
    assert "GitHub API request failed" in result.detail
    assert result.token_env == "GITHUB_PERSONAL_ACCESS_TOKEN"
