from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from memorycollection.integrations.base import IntegrationRecord


@dataclass(frozen=True)
class McpIntegrationConnector:
    connector_id: str
    display_name: str
    server_hint: str
    capabilities: tuple[str, ...] = ("collect", "mcp_ready", "requires_mcp_server")
    status: str = "scaffold"

    @property
    def notes(self) -> str:
        return self.server_hint

    def collect(self, *, query: str | None = None) -> list[IntegrationRecord]:
        return [
            IntegrationRecord(
                source_id=self.connector_id,
                record_id=f"{self.connector_id}-mcp-setup",
                title=f"{self.display_name} MCP connector setup",
                text=self.server_hint,
                created_at=datetime.now(timezone.utc).isoformat(),
                metadata={
                    "query": query or "",
                    "status": "needs_mcp_server",
                    "collection_kind": "mcp_scaffold",
                    "mcp_ready": True,
                },
            )
        ]