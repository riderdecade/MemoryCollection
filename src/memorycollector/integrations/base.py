from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class IntegrationRecord:
    source_id: str
    record_id: str
    title: str
    text: str
    created_at: str
    url: str = ""
    metadata: dict[str, object] = field(default_factory=dict)


class IntegrationConnector(Protocol):
    connector_id: str
    display_name: str
    capabilities: tuple[str, ...]

    def collect(self, *, query: str | None = None) -> list[IntegrationRecord]:
        ...


@dataclass(frozen=True)
class NullIntegrationConnector:
    connector_id: str = "none"
    display_name: str = "No external integrations"
    capabilities: tuple[str, ...] = ()

    def collect(self, *, query: str | None = None) -> list[IntegrationRecord]:
        return []
