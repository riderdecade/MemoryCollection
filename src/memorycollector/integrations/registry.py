from __future__ import annotations

from memorycollector.integrations.base import IntegrationConnector, NullIntegrationConnector, connector_metadata
from memorycollector.integrations.mcp_client import McpToolClient, mcp_client_from_environment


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
    def with_defaults(cls, *, mcp_clients: dict[str, McpToolClient] | None = None) -> "IntegrationRegistry":
        from memorycollector.integrations.app_mcp import AppMcpIntegrationConnector
        from memorycollector.integrations.app_profiles import list_app_memory_profiles
        from memorycollector.integrations.github import GitHubIntegrationConnector
        from memorycollector.integrations.google_workspace import GmailGoogleWorkspaceConnector, GoogleCalendarWorkspaceConnector

        client_map = mcp_clients or {}

        def client_for(connector_id: str) -> McpToolClient | None:
            return client_map.get(connector_id) or mcp_client_from_environment(connector_id)

        app_connectors = []
        for profile in list_app_memory_profiles():
            if profile.connector_id == "gmail":
                app_connectors.append(GmailGoogleWorkspaceConnector(mcp_client=client_for(profile.connector_id)))
            elif profile.connector_id == "google_calendar":
                app_connectors.append(GoogleCalendarWorkspaceConnector(mcp_client=client_for(profile.connector_id)))
            else:
                app_connectors.append(AppMcpIntegrationConnector(profile=profile, mcp_client=client_for(profile.connector_id)))

        return cls([GitHubIntegrationConnector(mcp_client=client_for("github")), *app_connectors])


DEFAULT_INTEGRATION_REGISTRY = IntegrationRegistry.with_defaults()
