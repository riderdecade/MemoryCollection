from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import json
import os
import platform
import shlex
import shutil
import subprocess
from typing import Protocol

from memorycollection.local_env import load_local_env


class McpToolClient(Protocol):
    configured: bool

    def call_tool(self, tool_name: str, arguments: dict | None = None) -> object:
        ...


@dataclass(frozen=True)
class UnconfiguredMcpClient:
    configured: bool = False

    def call_tool(self, tool_name: str, arguments: dict | None = None) -> object:
        raise RuntimeError(f"MCP client is not configured for tool {tool_name}")


class StdioMcpToolClient:
    configured = True

    def __init__(
        self,
        command: list[str],
        *,
        timeout_seconds: float = 30.0,
        process_runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    ):
        if not command:
            raise ValueError("MCP command must not be empty")
        self.command = command
        self.timeout_seconds = timeout_seconds
        self.process_runner = process_runner

    def call_tool(self, tool_name: str, arguments: dict | None = None) -> object:
        messages = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "memorycollection", "version": "0.1.0"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": arguments or {}},
            },
        ]
        stdout = _run_messages(
            self.command,
            messages,
            timeout_seconds=self.timeout_seconds,
            process_runner=self.process_runner,
        )
        return _extract_tool_result(stdout)


def probe_mcp_tools(
    command: list[str],
    *,
    timeout_seconds: float = 30.0,
    process_runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> list[dict[str, object]]:
    messages = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "memorycollection", "version": "0.1.0"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    ]
    stdout = _run_messages(command, messages, timeout_seconds=timeout_seconds, process_runner=process_runner)
    response = _extract_jsonrpc_response(stdout, response_id=2)
    if "error" in response:
        raise RuntimeError(str(response["error"]))
    result = response.get("result", {})
    tools = result.get("tools", []) if isinstance(result, dict) else []
    if not isinstance(tools, list):
        return []
    return [tool for tool in tools if isinstance(tool, dict)]


def mcp_client_from_environment(connector_id: str) -> McpToolClient | None:
    load_local_env()
    env_key = _command_env_key(connector_id)
    command_text = os.environ.get(env_key) or os.environ.get(f"MEMORYCOLLECTION_{connector_id.upper()}_MCP_COMMAND")
    if not command_text:
        return None
    return StdioMcpToolClient(_split_command(command_text))


def _command_env_key(connector_id: str) -> str:
    safe = "".join(char if char.isalnum() else "_" for char in connector_id).upper()
    return f"MEMORYCOLLECTION_MCP_{safe}_COMMAND"


def _split_command(command_text: str) -> list[str]:
    return shlex.split(command_text, posix=platform.system() != "Windows")


def _extract_tool_result(stdout: str) -> object:
    tool_response = _extract_jsonrpc_response(stdout, response_id=2)
    if not tool_response:
        return []
    if "error" in tool_response:
        raise RuntimeError(str(tool_response["error"]))
    result = tool_response.get("result", {})
    if isinstance(result, dict) and "content" in result:
        return _content_to_payload(result["content"])
    return result


def _content_to_payload(content: object) -> object:
    if not isinstance(content, list):
        return content
    text_parts: list[str] = []
    for item in content:
        if isinstance(item, dict) and item.get("type") == "text":
            text_parts.append(str(item.get("text", "")))
    text = "\n".join(part for part in text_parts if part).strip()
    if not text:
        return []
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return [{"id": "mcp-text", "title": "MCP text result", "text": text}]


def _run_messages(
    command: list[str],
    messages: list[dict[str, object]],
    *,
    timeout_seconds: float,
    process_runner: Callable[..., subprocess.CompletedProcess],
) -> str:
    resolved_command = _resolve_command(command)
    input_text = "\n".join(json.dumps(message, ensure_ascii=False) for message in messages) + "\n"
    result = process_runner(
        resolved_command,
        input=input_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_seconds,
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout or "MCP command failed").strip())
    return result.stdout or ""


def _resolve_command(command: list[str]) -> list[str]:
    if not command:
        return command
    resolved = shutil.which(command[0])
    if not resolved:
        return command
    return [resolved, *command[1:]]


def _extract_jsonrpc_response(stdout: str, *, response_id: int) -> dict[str, object]:
    response: dict[str, object] | None = None
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        if message.get("id") == response_id and isinstance(message, dict):
            response = message
    return response or {}
