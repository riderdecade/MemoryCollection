from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from memorycollection.integrations.app_profiles import AppMemoryProfile
from memorycollection.integrations.base import IntegrationRecord
from memorycollection.integrations.mcp_client import McpToolClient


@dataclass(frozen=True)
class AppMcpIntegrationConnector:
    profile: AppMemoryProfile
    mcp_client: McpToolClient | None = None
    capabilities: tuple[str, ...] = ("collect", "mcp_ready", "requires_mcp_server")
    status: str = "mcp_ready"

    @property
    def connector_id(self) -> str:
        return self.profile.connector_id

    @property
    def display_name(self) -> str:
        return self.profile.display_name

    @property
    def notes(self) -> str:
        return self.profile.server_hint

    @property
    def durable_memory_fields(self) -> tuple[str, ...]:
        return self.profile.durable_memory_fields

    def collect(self, *, query: str | None = None) -> list[IntegrationRecord]:
        if not self.mcp_client or not getattr(self.mcp_client, "configured", False):
            return [self._setup_record(query=query)]
        try:
            payload = self.mcp_client.call_tool(
                self.profile.mcp_tool,
                {"query": query or "", "durable_memory_fields": list(self.profile.durable_memory_fields)},
            )
        except Exception as exc:
            return [self._error_record(query=query, error=str(exc))]
        records = _payload_records(payload)
        collected_at = datetime.now(timezone.utc).isoformat()
        return [self._record_from_item(item, index=index, query=query, collected_at=collected_at) for index, item in enumerate(records, 1)]

    def _setup_record(self, *, query: str | None = None) -> IntegrationRecord:
        return IntegrationRecord(
            source_id=self.connector_id,
            record_id=f"{self.connector_id}-mcp-setup",
            title=f"{self.display_name} MCP connector setup",
            text=self.profile.server_hint,
            created_at=datetime.now(timezone.utc).isoformat(),
            metadata={
                "query": query or "",
                "status": "needs_mcp_server",
                "collection_kind": "mcp_setup",
                "source_type": "mcp",
                "provenance": f"{self.connector_id}_mcp_setup",
                "mcp_ready": True,
                "durable_memory_fields": list(self.profile.durable_memory_fields),
                "example_queries": list(self.profile.example_queries),
            },
        )

    def _error_record(self, *, query: str | None = None, error: str) -> IntegrationRecord:
        return IntegrationRecord(
            source_id=self.connector_id,
            record_id=f"{self.connector_id}-mcp-error",
            title=f"{self.display_name} MCP connector error",
            text=error,
            created_at=datetime.now(timezone.utc).isoformat(),
            metadata={
                "query": query or "",
                "status": "mcp_error",
                "error": error,
                "collection_kind": "mcp_error",
                "source_type": "mcp",
                "provenance": f"{self.connector_id}_mcp_error",
                "mcp_tool": self.profile.mcp_tool,
                "mcp_ready": True,
            },
        )

    def _record_from_item(self, item: dict, *, index: int, query: str | None, collected_at: str) -> IntegrationRecord:
        record_id = str(item.get("id") or item.get("record_id") or item.get("url") or f"item-{index}")
        metadata = {key: value for key, value in item.items() if key not in {"id", "record_id", "title", "text", "created_at", "url"}}
        metadata.update(
            {
                "query": query or "",
                "collection_kind": "app_mcp_memory",
                "source_type": "mcp",
                "provenance": f"{self.connector_id}_mcp",
                "mcp_tool": self.profile.mcp_tool,
                "collected_at": collected_at,
                "durable_memory_fields": list(self.profile.durable_memory_fields),
            }
        )
        return IntegrationRecord(
            source_id=self.connector_id,
            record_id=record_id,
            title=str(item.get("title") or f"{self.display_name} memory item {index}"),
            text=str(item.get("text") or item.get("summary") or item),
            created_at=str(item.get("created_at") or collected_at),
            url=str(item.get("url") or ""),
            metadata=metadata,
        )


def _payload_records(payload: object) -> list[dict]:
    if isinstance(payload, dict):
        records = payload.get("records") or payload.get("items") or payload.get("data") or []
    else:
        records = payload
    if not isinstance(records, list):
        return []
    return [item for item in records if isinstance(item, dict)]
