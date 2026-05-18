from __future__ import annotations

from memorycollector.integrations.base import IntegrationConnector, NullIntegrationConnector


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


DEFAULT_INTEGRATION_REGISTRY = IntegrationRegistry()
