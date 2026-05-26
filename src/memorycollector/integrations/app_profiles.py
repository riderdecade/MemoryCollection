from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AppMemoryProfile:
    connector_id: str
    display_name: str
    mcp_tool: str
    durable_memory_fields: tuple[str, ...]
    server_hint: str
    example_queries: tuple[str, ...]


APP_MEMORY_PROFILES: dict[str, AppMemoryProfile] = {
    "gmail": AppMemoryProfile(
        connector_id="gmail",
        display_name="Gmail",
        mcp_tool="gmail.search_memory",
        durable_memory_fields=("important correspondents", "threads", "decisions", "commitments", "recurring topics"),
        server_hint="Configure a Gmail MCP server with user-authorized read access to selected labels or search queries.",
        example_queries=("recent important decisions", "commitments from email"),
    ),
    "google_calendar": AppMemoryProfile(
        connector_id="google_calendar",
        display_name="Google Calendar",
        mcp_tool="google_calendar.search_memory",
        durable_memory_fields=("meetings", "deadlines", "recurring commitments", "collaborators"),
        server_hint="Configure a calendar MCP server with user-authorized calendar read access.",
        example_queries=("upcoming deadlines", "recurring meetings"),
    ),
    "google_drive": AppMemoryProfile(
        connector_id="google_drive",
        display_name="Google Drive",
        mcp_tool="google_drive.search_memory",
        durable_memory_fields=("documents", "folders", "project notes", "shared decisions"),
        server_hint="Configure a Google Drive MCP server scoped to user-selected folders or documents.",
        example_queries=("project docs", "research notes"),
    ),
    "notion": AppMemoryProfile(
        connector_id="notion",
        display_name="Notion",
        mcp_tool="notion.search_memory",
        durable_memory_fields=("pages", "databases", "project notes", "personal knowledge base"),
        server_hint="Configure a Notion MCP server with access to selected pages and databases.",
        example_queries=("active projects", "decision log"),
    ),
    "slack": AppMemoryProfile(
        connector_id="slack",
        display_name="Slack",
        mcp_tool="slack.search_memory",
        durable_memory_fields=("channels", "threads", "saved messages", "action items", "collaborators"),
        server_hint="Configure a Slack MCP server with workspace scopes approved by the user.",
        example_queries=("saved decisions", "active blockers"),
    ),
    "microsoft_teams": AppMemoryProfile(
        connector_id="microsoft_teams",
        display_name="Microsoft Teams",
        mcp_tool="microsoft_teams.search_memory",
        durable_memory_fields=("chats", "channels", "meetings", "action items", "collaborators"),
        server_hint="Configure a Microsoft Teams MCP server with user-approved Microsoft Graph scopes.",
        example_queries=("project chats", "meeting followups"),
    ),
    "outlook_mail": AppMemoryProfile(
        connector_id="outlook_mail",
        display_name="Outlook Mail",
        mcp_tool="outlook_mail.search_memory",
        durable_memory_fields=("mail threads", "correspondents", "decisions", "commitments"),
        server_hint="Configure an Outlook/Microsoft Graph MCP server with selected mailbox read scopes.",
        example_queries=("important mail decisions", "followups"),
    ),
    "linkedin": AppMemoryProfile(
        connector_id="linkedin",
        display_name="LinkedIn",
        mcp_tool="linkedin.search_memory",
        durable_memory_fields=("profile", "network", "posts", "career context", "organizations"),
        server_hint="Configure a LinkedIn MCP server or export importer with user-authorized profile/activity access.",
        example_queries=("career context", "professional network"),
    ),
    "jira": AppMemoryProfile(
        connector_id="jira",
        display_name="Jira",
        mcp_tool="jira.search_memory",
        durable_memory_fields=("issues", "projects", "ownership", "blockers", "release cadence"),
        server_hint="Configure a Jira MCP server with project scopes approved by the user.",
        example_queries=("assigned issues", "project blockers"),
    ),
    "linear": AppMemoryProfile(
        connector_id="linear",
        display_name="Linear",
        mcp_tool="linear.search_memory",
        durable_memory_fields=("issues", "projects", "cycles", "ownership", "blockers"),
        server_hint="Configure a Linear MCP server with workspace scopes approved by the user.",
        example_queries=("active cycle", "assigned issues"),
    ),
}


def list_app_memory_profiles() -> list[AppMemoryProfile]:
    return list(APP_MEMORY_PROFILES.values())
