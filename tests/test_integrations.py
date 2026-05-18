from __future__ import annotations

from dataclasses import dataclass

from memorycollector.integrations import IntegrationRecord, IntegrationRegistry, NullIntegrationConnector


@dataclass
class FakeConnector:
    connector_id: str = "fake"
    display_name: str = "Fake Source"
    capabilities: tuple[str, ...] = ("collect",)

    def collect(self, *, query: str | None = None) -> list[IntegrationRecord]:
        return [
            IntegrationRecord(
                source_id="fake",
                record_id="record-1",
                title="Synthetic record",
                text="Synthetic external context.",
                created_at="2026-05-18T00:00:00+00:00",
                url="https://example.test/record-1",
                metadata={"query": query or ""},
            )
        ]


def test_null_integration_connector_is_stable_noop():
    connector = NullIntegrationConnector()

    assert connector.connector_id == "none"
    assert connector.display_name == "No external integrations"
    assert connector.capabilities == ()
    assert connector.collect() == []


def test_integration_registry_registers_and_lists_connectors():
    registry = IntegrationRegistry()
    fake = FakeConnector()

    registry.register(fake)

    assert registry.get("fake") is fake
    assert [connector.connector_id for connector in registry.list()] == ["none", "fake"]
    assert registry.get("fake").collect(query="memory")[0].metadata == {"query": "memory"}
