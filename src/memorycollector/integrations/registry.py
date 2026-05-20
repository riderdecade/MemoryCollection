from __future__ import annotations

from memorycollector.integrations.base import IntegrationConnector, NullIntegrationConnector, connector_metadata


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
        from memorycollector.integrations.github import GitHubIntegrationConnector

        return cls([GitHubIntegrationConnector()])


DEFAULT_INTEGRATION_REGISTRY = IntegrationRegistry.with_defaults()
