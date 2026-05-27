from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AgentProductProfile:
    id: str
    name: str
    status: str
    invocation_surfaces: tuple[str, ...]
    supported_entrypoints: tuple[str, ...]
    notes: str

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status,
            "invocation_surfaces": list(self.invocation_surfaces),
            "supported_entrypoints": list(self.supported_entrypoints),
            "notes": self.notes,
        }


AGENT_PRODUCT_PROFILES: tuple[AgentProductProfile, ...] = (
    AgentProductProfile(
        id="codex",
        name="Codex CLI / Codex-style coding agent",
        status="verified",
        invocation_surfaces=("terminal", "repo_cli"),
        supported_entrypoints=("capabilities", "agent-task", "onboarding", "migrate-fresh", "collect-integration"),
        notes="Use the stable CLI/API surface; no product-specific MemoryCollector branch is required.",
    ),
    AgentProductProfile(
        id="cursor",
        name="Cursor",
        status="verified",
        invocation_surfaces=("terminal", "editor_agent"),
        supported_entrypoints=("capabilities", "agent-task", "onboarding", "migrate-fresh"),
        notes="Cursor can run the same CLI commands from the workspace terminal.",
    ),
    AgentProductProfile(
        id="claude_code",
        name="Claude Code / cc",
        status="verified",
        invocation_surfaces=("terminal", "repo_agent"),
        supported_entrypoints=("capabilities", "agent-task", "onboarding", "migrate-fresh"),
        notes="Claude Code should prefer MemoryCollector CLI commands over ad-hoc browser scripts.",
    ),
    AgentProductProfile(
        id="github_copilot",
        name="GitHub Copilot Chat",
        status="verified",
        invocation_surfaces=("vscode_agent", "terminal"),
        supported_entrypoints=("capabilities", "agent-task", "onboarding"),
        notes="Copilot can consume capability JSON and run CLI commands through VS Code terminals.",
    ),
    AgentProductProfile(
        id="hermes",
        name="Hermes-style agent product",
        status="adapter_ready",
        invocation_surfaces=("terminal", "agent_shell", "repo_agent"),
        supported_entrypoints=("capabilities", "agent-task", "onboarding", "migrate-fresh", "collect-integration"),
        notes="Generic adapter-ready profile for Hermes-like agents that can run local CLI commands and read workspace files.",
    ),
    AgentProductProfile(
        id="openclaw",
        name="OpenClaw-style agent product",
        status="adapter_ready",
        invocation_surfaces=("terminal", "agent_shell", "repo_agent"),
        supported_entrypoints=("capabilities", "agent-task", "onboarding", "migrate-fresh", "collect-integration"),
        notes="Generic adapter-ready profile for OpenClaw-like agents that mount a repo and execute local commands.",
    ),
)


def list_agent_product_profiles() -> list[AgentProductProfile]:
    return list(AGENT_PRODUCT_PROFILES)