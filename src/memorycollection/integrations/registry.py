from __future__ import annotations

from memorycollection.integrations.base import IntegrationConnector, NullIntegrationConnector, connector_metadata


class IntegrationRegistry:
    def __init__(self, connectors: list[IntegrationConnector] | None = None):
        self._connectors: dict[str, IntegrationConnector] = {}
        self.register(NullIntegrationConnector())
        for connector in connectors or []:
            self.register(connector)

    def register(self, connector: IntegrationConnector) -> None:
        if not connector.connector_id:
            raise ValueError("Integration connector_id must not be blank")
        self._connectors[connector.connector_id] = connector

    def get(self, connector_id: str) -> IntegrationConnector:
        return self._connectors[connector_id]

    def list(self) -> list[IntegrationConnector]:
        return list(self._connectors.values())

    def list_metadata(self) -> list[dict[str, object]]:
        return [connector_metadata(connector) for connector in self.list()]

    @classmethod
    def with_defaults(cls) -> "IntegrationRegistry":
        from memorycollection.integrations.google_workspace import GmailGoogleWorkspaceConnector, GoogleCalendarWorkspaceConnector
        from memorycollection.integrations.github import GitHubIntegrationConnector
        from memorycollection.integrations.mcp import McpIntegrationConnector
        from memorycollection.integrations.notion import NotionIntegrationConnector

        return cls(
            [
                GitHubIntegrationConnector(),
                GmailGoogleWorkspaceConnector(),
                GoogleCalendarWorkspaceConnector(),
                McpIntegrationConnector(
                    connector_id="slack",
                    display_name="Slack",
                    server_hint="Configure a Slack MCP server to collect durable workspace memory from channels, threads, and saved messages.",
                ),
                McpIntegrationConnector(
                    connector_id="linkedin",
                    display_name="LinkedIn",
                    server_hint="Configure a LinkedIn MCP server to collect profile, network, posts, and career context with user authorization.",
                ),
                NotionIntegrationConnector(),
                McpIntegrationConnector(
                    connector_id="google_drive",
                    display_name="Google Drive",
                    server_hint="Configure a Google Drive MCP server to collect document and folder context selected by the user.",
                ),
                McpIntegrationConnector(
                    connector_id="calendar",
                    display_name="Calendar",
                    server_hint="Configure a calendar MCP server to collect meetings, plans, deadlines, and recurring commitments.",
                ),
            ]
        )


DEFAULT_INTEGRATION_REGISTRY = IntegrationRegistry.with_defaults()
