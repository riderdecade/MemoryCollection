from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
import os
import subprocess

from memorycollection.integrations.app_profiles import APP_MEMORY_PROFILES
from memorycollection.integrations.github import probe_github_account_connection
from memorycollection.integrations.notion import probe_notion_api_connection
from memorycollection.integrations.mcp_client import probe_mcp_tools, _command_env_key, _split_command
from memorycollection.local_env import load_local_env


GITHUB_NATIVE_EXPECTED_TOOLS = (
    "github.get_profile",
    "github.list_starred_repositories",
    "github.list_repositories",
    "github.list_recent_events",
    "github.list_issues",
    "github.list_pull_requests",
)

GITHUB_OFFICIAL_EXPECTED_TOOLS = (
    "search_users",
    "search_repositories",
    "list_commits",
    "search_issues",
)

GOOGLE_WORKSPACE_CONNECTORS = {"gmail", "google_calendar"}
TOKEN_FIRST_CONNECTORS = {"notion"}


@dataclass(frozen=True)
class IntegrationProbeResult:
    connector_id: str
    configured: bool
    server_reachable: bool
    compatible: bool
    status: str
    detail: str
    command_env: str
    legacy_command_env: str
    command_preview: str = ""
    expected_tools: tuple[str, ...] = ()
    available_tools: tuple[str, ...] = ()
    matched_tools: tuple[str, ...] = ()
    missing_tools: tuple[str, ...] = ()
    auth_status: str = ""
    auth_detail: str = ""
    auth_account_login: str = ""
    auth_account_name: str = ""
    auth_account_url: str = ""
    auth_scopes: tuple[str, ...] = ()
    auth_token_env: str = ""

    def as_dict(self) -> dict[str, object]:
        return {
            "connector_id": self.connector_id,
            "configured": self.configured,
            "server_reachable": self.server_reachable,
            "compatible": self.compatible,
            "status": self.status,
            "detail": self.detail,
            "command_env": self.command_env,
            "legacy_command_env": self.legacy_command_env,
            "command_preview": self.command_preview,
            "expected_tools": list(self.expected_tools),
            "available_tools": list(self.available_tools),
            "matched_tools": list(self.matched_tools),
            "missing_tools": list(self.missing_tools),
            "auth_status": self.auth_status,
            "auth_detail": self.auth_detail,
            "auth_account_login": self.auth_account_login,
            "auth_account_name": self.auth_account_name,
            "auth_account_url": self.auth_account_url,
            "auth_scopes": list(self.auth_scopes),
            "auth_token_env": self.auth_token_env,
        }


def probe_integration_connector(
    connector_id: str,
    *,
    environ: Mapping[str, str] | None = None,
    process_runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    timeout_seconds: float = 30.0,
) -> IntegrationProbeResult:
    if environ is None:
        load_local_env()
    env = environ if environ is not None else os.environ
    command_env = _command_env_key(connector_id)
    legacy_command_env = f"MEMORYCOLLECTION_{connector_id.upper()}_MCP_COMMAND"
    command_text = env.get(command_env) or env.get(legacy_command_env)
    toolsets = _expected_toolsets(connector_id)
    default_expected_tools = toolsets[0] if toolsets else ()
    auth_kwargs = _auth_kwargs(connector_id=connector_id, environ=env, timeout_seconds=timeout_seconds)
    if connector_id in TOKEN_FIRST_CONNECTORS and auth_kwargs.get("auth_status") == "authenticated":
        return IntegrationProbeResult(
            connector_id=connector_id,
            configured=True,
            server_reachable=False,
            compatible=True,
            status=str(auth_kwargs.get("auth_status") or "authenticated"),
            detail=str(auth_kwargs.get("auth_detail") or "Authenticated token is configured."),
            command_env=command_env,
            legacy_command_env=legacy_command_env,
            expected_tools=(),
            **auth_kwargs,
        )
    if connector_id in TOKEN_FIRST_CONNECTORS and auth_kwargs.get("auth_status") == "auth_error":
        return IntegrationProbeResult(
            connector_id=connector_id,
            configured=True,
            server_reachable=False,
            compatible=False,
            status="auth_error",
            detail=str(auth_kwargs.get("auth_detail") or "Token authentication failed."),
            command_env=command_env,
            legacy_command_env=legacy_command_env,
            expected_tools=(),
            **auth_kwargs,
        )
    if auth_kwargs.get("auth_status") == "auth_error":
        return IntegrationProbeResult(
            connector_id=connector_id,
            configured=True,
            server_reachable=False,
            compatible=False,
            status="auth_error",
            detail=str(auth_kwargs.get("auth_detail") or "Connector authentication failed."),
            command_env=command_env,
            legacy_command_env=legacy_command_env,
            expected_tools=default_expected_tools,
            **auth_kwargs,
        )
    if not command_text:
        if connector_id in GOOGLE_WORKSPACE_CONNECTORS and auth_kwargs.get("auth_status") == "configured":
            return IntegrationProbeResult(
                connector_id=connector_id,
                configured=True,
                server_reachable=False,
                compatible=True,
                status="google_oauth_configured",
                detail="Google OAuth credentials are configured for the API connector. MCP command is optional.",
                command_env=command_env,
                legacy_command_env=legacy_command_env,
                expected_tools=default_expected_tools,
                **auth_kwargs,
            )
        return IntegrationProbeResult(
            connector_id=connector_id,
            configured=False,
            server_reachable=False,
            compatible=False,
            status="not_configured",
            detail=_not_configured_detail(connector_id, command_env, legacy_command_env, auth_kwargs),
            command_env=command_env,
            legacy_command_env=legacy_command_env,
            expected_tools=default_expected_tools,
            **auth_kwargs,
        )
    command = _split_command(command_text)
    try:
        tools = probe_mcp_tools(command, timeout_seconds=timeout_seconds, process_runner=process_runner)
    except Exception as exc:
        return IntegrationProbeResult(
            connector_id=connector_id,
            configured=True,
            server_reachable=False,
            compatible=False,
            status="server_error",
            detail=str(exc),
            command_env=command_env,
            legacy_command_env=legacy_command_env,
            command_preview=_command_preview(command),
            expected_tools=default_expected_tools,
            **auth_kwargs,
        )
    available_tools = tuple(sorted(str(tool.get("name")) for tool in tools if tool.get("name")))
    expected_tools = _best_matching_toolset(toolsets, available_tools)
    matched_tools = tuple(tool for tool in expected_tools if tool in available_tools)
    missing_tools = tuple(tool for tool in expected_tools if tool not in available_tools)
    compatible = bool(expected_tools) and not missing_tools
    status = "compatible" if compatible else "tool_mismatch"
    detail = (
        "MCP server is reachable and expected tools are available."
        if compatible
        else "MCP server is reachable but expected tool names are missing."
    )
    return IntegrationProbeResult(
        connector_id=connector_id,
        configured=True,
        server_reachable=True,
        compatible=compatible,
        status=status,
        detail=detail,
        command_env=command_env,
        legacy_command_env=legacy_command_env,
        command_preview=_command_preview(command),
        expected_tools=expected_tools,
        available_tools=available_tools,
        matched_tools=matched_tools,
        missing_tools=missing_tools,
        **auth_kwargs,
    )


def _expected_toolsets(connector_id: str) -> tuple[tuple[str, ...], ...]:
    if connector_id == "github":
        return (GITHUB_NATIVE_EXPECTED_TOOLS, GITHUB_OFFICIAL_EXPECTED_TOOLS)
    profile = APP_MEMORY_PROFILES.get(connector_id)
    if profile:
        return ((profile.mcp_tool,),)
    return ()


def _best_matching_toolset(toolsets: tuple[tuple[str, ...], ...], available_tools: tuple[str, ...]) -> tuple[str, ...]:
    if not toolsets:
        return ()
    for toolset in toolsets:
        if all(tool in available_tools for tool in toolset):
            return toolset
    return max(toolsets, key=lambda toolset: sum(tool in available_tools for tool in toolset))


def _command_preview(command: list[str]) -> str:
    if len(command) <= 4:
        return " ".join(command)
    return " ".join([*command[:4], "..."])


def _auth_kwargs(*, connector_id: str, environ: Mapping[str, str], timeout_seconds: float) -> dict[str, object]:
    if connector_id in GOOGLE_WORKSPACE_CONNECTORS:
        return _google_oauth_kwargs(connector_id=connector_id, environ=environ)
    if connector_id == "notion":
        result = probe_notion_api_connection(environ=environ, timeout_seconds=timeout_seconds)
        return {
            "auth_status": result.status,
            "auth_detail": result.detail,
            "auth_account_login": result.bot_name,
            "auth_account_name": result.workspace_name,
            "auth_account_url": "",
            "auth_scopes": (),
            "auth_token_env": result.token_env,
        }
    if connector_id != "github":
        return {}
    auth_result = probe_github_account_connection(environ=environ, timeout_seconds=timeout_seconds)
    return {
        "auth_status": auth_result.status,
        "auth_detail": auth_result.detail,
        "auth_account_login": str(auth_result.account.get("login") or ""),
        "auth_account_name": str(auth_result.account.get("name") or ""),
        "auth_account_url": str(auth_result.account.get("html_url") or auth_result.account.get("url") or ""),
        "auth_scopes": auth_result.scopes,
        "auth_token_env": auth_result.token_env,
    }


def _google_oauth_kwargs(*, connector_id: str, environ: Mapping[str, str]) -> dict[str, object]:
    connector_prefix = f"MEMORYCOLLECTION_{connector_id.upper()}_"
    google_prefix = "MEMORYCOLLECTION_GOOGLE_"

    def read(name: str) -> str:
        return environ.get(connector_prefix + name) or environ.get(google_prefix + name) or ""

    if read("ACCESS_TOKEN"):
        return {
            "auth_status": "configured",
            "auth_detail": "Google OAuth access token is configured.",
            "auth_token_env": connector_prefix + "ACCESS_TOKEN" if environ.get(connector_prefix + "ACCESS_TOKEN") else google_prefix + "ACCESS_TOKEN",
        }
    missing = []
    for name in ("CLIENT_ID", "CLIENT_SECRET", "REFRESH_TOKEN"):
        if not read(name):
            missing.append(google_prefix + name)
    if not missing:
        refresh_env = connector_prefix + "REFRESH_TOKEN" if environ.get(connector_prefix + "REFRESH_TOKEN") else google_prefix + "REFRESH_TOKEN"
        return {
            "auth_status": "configured",
            "auth_detail": "Google OAuth refresh credentials are configured.",
            "auth_token_env": refresh_env,
        }
    return {
        "auth_status": "not_configured",
        "auth_detail": "Missing Google OAuth configuration: " + ", ".join(missing),
        "auth_token_env": "",
    }


def _not_configured_detail(connector_id: str, command_env: str, legacy_command_env: str, auth_kwargs: dict[str, object]) -> str:
    if connector_id in GOOGLE_WORKSPACE_CONNECTORS:
        return f"No Google OAuth credentials or MCP command configured. Set Google OAuth values in local.env, or set {command_env} or {legacy_command_env}. {auth_kwargs.get('auth_detail', '')}".strip()
    return f"No MCP command configured. Set {command_env} or {legacy_command_env}."
