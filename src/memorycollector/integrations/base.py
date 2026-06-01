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

    def as_dict(self) -> dict[str, object]:
        return {
            "source_id": self.source_id,
            "record_id": self.record_id,
            "title": self.title,
            "text": self.text,
            "created_at": self.created_at,
            "url": self.url,
            "metadata": self.metadata,
        }


class IntegrationConnector(Protocol):
    connector_id: str
    display_name: str
    capabilities: tuple[str, ...]
    status: str

    def collect(self, *, query: str | None = None) -> list[IntegrationRecord]:
        ...


@dataclass(frozen=True)
class NullIntegrationConnector:
    connector_id: str = "none"
    display_name: str = "No external integrations"
    capabilities: tuple[str, ...] = ()

    def collect(self, *, query: str | None = None) -> list[IntegrationRecord]:
        return []


def connector_metadata(connector: IntegrationConnector) -> dict[str, object]:
    payload = {
        "connector_id": connector.connector_id,
        "display_name": connector.display_name,
        "capabilities": list(connector.capabilities),
        "status": getattr(connector, "status", "available"),
        "notes": getattr(connector, "notes", ""),
    }
    credential_env_key = getattr(connector, "credential_env_key", "")
    if credential_env_key:
        payload["credential_env_key"] = credential_env_key
        payload["credential_label"] = getattr(connector, "credential_label", credential_env_key)
        payload["linkable"] = True
    return payload
