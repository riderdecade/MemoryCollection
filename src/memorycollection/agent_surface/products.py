from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AgentProductProfile:
    id: str
    name: str
    status: str
    family: str
    aliases: tuple[str, ...]
    mounting_mode: str
    invocation_surfaces: tuple[str, ...]
    supported_entrypoints: tuple[str, ...]
    bootstrap_steps: tuple[str, ...]
    workflow_hints: tuple[str, ...]
    notes: str

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status,
            "family": self.family,
            "aliases": list(self.aliases),
            "mounting_mode": self.mounting_mode,
            "invocation_surfaces": list(self.invocation_surfaces),
            "supported_entrypoints": list(self.supported_entrypoints),
            "bootstrap_steps": list(self.bootstrap_steps),
            "workflow_hints": list(self.workflow_hints),
            "notes": self.notes,
        }


DEFAULT_BOOTSTRAP_STEPS = (
    "Run `python -m memorycollection.cli capabilities --json` before choosing any workflow.",
    "Use `python -m memorycollection.cli onboarding --source-provider <source> --target-provider <target>` for setup and readiness steps.",
    "Use `python -m memorycollection.cli agent-task --source-provider <source> --target-provider <target>` when an agent needs a step-by-step execution prompt.",
    "Run concrete work through stable CLI commands such as `migrate-fresh`, `collect-integration`, and `memory-records`.",
)


DEFAULT_WORKFLOW_HINTS = (
    "Prefer MemoryCollection CLI/API entrypoints over handwritten browser automation.",
    "Pause with USER_ACTION_REQUIRED for login, CAPTCHA, MFA, account selection, suspicious-login checks, or missing chat inputs.",
    "Use new provider chats for extraction and injection, and close unused tabs or pages opened by the agent when they could confuse the next interaction.",
    "Do not request, print, store, or bypass user credentials or provider trust checks.",
)


AGENT_PRODUCT_PROFILES: tuple[AgentProductProfile, ...] = (
    AgentProductProfile(
        id="codex",
        name="Codex CLI / Codex-style coding agent",
        status="verified",
        family="global_coding_agent",
        aliases=("codex", "codex_cli", "codex-style"),
        mounting_mode="repo_cli_workspace",
        invocation_surfaces=("terminal", "repo_cli"),
        supported_entrypoints=("capabilities", "agent-task", "onboarding", "migrate-fresh", "collect-integration"),
        bootstrap_steps=DEFAULT_BOOTSTRAP_STEPS,
        workflow_hints=DEFAULT_WORKFLOW_HINTS,
        notes="Use the stable CLI/API surface; no product-specific MemoryCollection branch is required.",
    ),
    AgentProductProfile(
        id="cursor",
        name="Cursor",
        status="verified",
        family="global_editor_agent",
        aliases=("cursor", "cursor_agent"),
        mounting_mode="editor_terminal_workspace",
        invocation_surfaces=("terminal", "editor_agent"),
        supported_entrypoints=("capabilities", "agent-task", "onboarding", "migrate-fresh"),
        bootstrap_steps=DEFAULT_BOOTSTRAP_STEPS,
        workflow_hints=DEFAULT_WORKFLOW_HINTS,
        notes="Cursor can run the same CLI commands from the workspace terminal.",
    ),
    AgentProductProfile(
        id="claude_code",
        name="Claude Code / cc",
        status="verified",
        family="global_coding_agent",
        aliases=("claude_code", "cc", "claude-code"),
        mounting_mode="repo_cli_workspace",
        invocation_surfaces=("terminal", "repo_agent"),
        supported_entrypoints=("capabilities", "agent-task", "onboarding", "migrate-fresh"),
        bootstrap_steps=DEFAULT_BOOTSTRAP_STEPS,
        workflow_hints=DEFAULT_WORKFLOW_HINTS,
        notes="Claude Code should prefer MemoryCollection CLI commands over ad-hoc browser scripts.",
    ),
    AgentProductProfile(
        id="github_copilot",
        name="GitHub Copilot Chat",
        status="verified",
        family="global_editor_agent",
        aliases=("github_copilot", "copilot", "copilot_chat"),
        mounting_mode="editor_terminal_workspace",
        invocation_surfaces=("vscode_agent", "terminal"),
        supported_entrypoints=("capabilities", "agent-task", "onboarding"),
        bootstrap_steps=DEFAULT_BOOTSTRAP_STEPS,
        workflow_hints=DEFAULT_WORKFLOW_HINTS,
        notes="Copilot can consume capability JSON and run CLI commands through VS Code terminals.",
    ),
    AgentProductProfile(
        id="hermes",
        name="Hermes-style agent product",
        status="adapter_ready",
        family="generic_workspace_agent",
        aliases=("hermes", "hermes-style"),
        mounting_mode="repo_cli_workspace",
        invocation_surfaces=("terminal", "agent_shell", "repo_agent"),
        supported_entrypoints=("capabilities", "agent-task", "onboarding", "migrate-fresh", "collect-integration"),
        bootstrap_steps=DEFAULT_BOOTSTRAP_STEPS,
        workflow_hints=DEFAULT_WORKFLOW_HINTS,
        notes="Generic adapter-ready profile for Hermes-like agents that can run local CLI commands and read workspace files.",
    ),
    AgentProductProfile(
        id="openclaw",
        name="OpenClaw-style agent product",
        status="adapter_ready",
        family="generic_workspace_agent",
        aliases=("openclaw", "openclaw-style"),
        mounting_mode="repo_cli_workspace",
        invocation_surfaces=("terminal", "agent_shell", "repo_agent"),
        supported_entrypoints=("capabilities", "agent-task", "onboarding", "migrate-fresh", "collect-integration"),
        bootstrap_steps=DEFAULT_BOOTSTRAP_STEPS,
        workflow_hints=DEFAULT_WORKFLOW_HINTS,
        notes="Generic adapter-ready profile for OpenClaw-like agents that mount a repo and execute local commands.",
    ),
    AgentProductProfile(
        id="workbuddy",
        name="WorkBuddy",
        status="adapter_ready",
        family="domestic_workspace_agent",
        aliases=("workbuddy", "work-buddy", "work_buddy"),
        mounting_mode="repo_cli_workspace",
        invocation_surfaces=("terminal", "agent_shell", "repo_agent", "workspace_agent"),
        supported_entrypoints=("capabilities", "agent-task", "onboarding", "migrate-fresh", "collect-integration", "memory-records"),
        bootstrap_steps=DEFAULT_BOOTSTRAP_STEPS,
        workflow_hints=DEFAULT_WORKFLOW_HINTS,
        notes="Adapter-ready profile for WorkBuddy-style domestic agents that can read a repo, run local commands, and follow MemoryCollection capability JSON.",
    ),
    AgentProductProfile(
        id="domestic_workspace_agent",
        name="Generic domestic workspace agent",
        status="adapter_ready",
        family="domestic_workspace_agent",
        aliases=("domestic_workspace_agent", "cn_agent_shell", "chinese_workspace_agent", "workspace_agent_cn"),
        mounting_mode="repo_cli_workspace",
        invocation_surfaces=("terminal", "agent_shell", "repo_agent", "workspace_agent"),
        supported_entrypoints=("capabilities", "agent-task", "onboarding", "migrate-fresh", "collect-integration", "memory-records"),
        bootstrap_steps=DEFAULT_BOOTSTRAP_STEPS,
        workflow_hints=DEFAULT_WORKFLOW_HINTS,
        notes="Generic adapter-ready profile for domestic agent products with repo access and command execution, regardless of harness or base model.",
    ),
)


def list_agent_product_profiles() -> list[AgentProductProfile]:
    return list(AGENT_PRODUCT_PROFILES)