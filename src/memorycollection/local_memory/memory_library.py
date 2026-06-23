from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from typing import Any, Literal

from memorycollection.integration_memory import IntegrationMemoryRecord, JsonIntegrationMemoryStore
from memorycollection.models import MemorySnapshot
from memorycollection.storage import JsonSnapshotStore, SnapshotNotFoundError


MemoryStoreKind = Literal["snapshot", "integration"]


@dataclass(frozen=True)
class MemoryLibraryRecord:
    memory_id: str
    store: MemoryStoreKind
    source_id: str
    source_type: str
    title: str
    text: str
    summary: str
    tags: list[str]
    created_at: str
    updated_at: str
    collected_at: str
    url: str = ""
    provenance: str = ""
    metadata: dict[str, Any] | None = None

    def as_dict(self, *, include_metadata: bool = True, include_text: bool = True) -> dict[str, object]:
        payload = asdict(self)
        if not include_text:
            payload.pop("text", None)
        if include_metadata:
            payload["metadata"] = self.metadata or {}
        else:
            payload.pop("metadata", None)
        return payload


@dataclass(frozen=True)
class MemoryLibrarySource:
    source_id: str
    source_type: str
    store: MemoryStoreKind
    count: int

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class MemoryLibraryUpdate:
    title: str | None = None
    text: str | None = None
    summary: str | None = None
    tags: list[str] | None = None


class MemoryLibrary:
    def __init__(self, snapshot_store: JsonSnapshotStore, integration_store: JsonIntegrationMemoryStore):
        self.snapshot_store = snapshot_store
        self.integration_store = integration_store

    def list_records(
        self,
        *,
        source_id: str | None = None,
        source_type: str | None = None,
        store: MemoryStoreKind | None = None,
    ) -> list[MemoryLibraryRecord]:
        records: list[MemoryLibraryRecord] = []
        if store in (None, "snapshot"):
            records.extend(_record_from_snapshot(snapshot) for snapshot in self.snapshot_store.list())
        if store in (None, "integration"):
            records.extend(_record_from_integration(record) for record in self.integration_store.list_records())
        if source_id:
            records = [record for record in records if record.source_id == source_id]
        if source_type:
            records = [record for record in records if record.source_type == source_type]
        return sorted(records, key=lambda record: (_timestamp_key(record), record.memory_id), reverse=True)

    def list_sources(self) -> list[MemoryLibrarySource]:
        counts: dict[tuple[str, str, MemoryStoreKind], int] = {}
        for record in self.list_records():
            key = (record.source_id, record.source_type, record.store)
            counts[key] = counts.get(key, 0) + 1
        return [
            MemoryLibrarySource(source_id=source_id, source_type=source_type, store=store, count=count)
            for (source_id, source_type, store), count in sorted(counts.items())
        ]

    def update_record(self, memory_id: str, update: MemoryLibraryUpdate) -> MemoryLibraryRecord:
        if memory_id.startswith("snapshot:"):
            return self._update_snapshot(memory_id.removeprefix("snapshot:"), update)
        if memory_id.startswith("integration:"):
            return self._update_integration(memory_id.removeprefix("integration:"), update)
        raise KeyError(memory_id)

    def get_record(self, memory_id: str) -> MemoryLibraryRecord:
        if memory_id.startswith("snapshot:"):
            return _record_from_snapshot(self.snapshot_store.get(memory_id.removeprefix("snapshot:")))
        if memory_id.startswith("integration:"):
            return _record_from_integration(self.integration_store.get_record(memory_id.removeprefix("integration:")))
        raise KeyError(memory_id)

    def delete_record(self, memory_id: str) -> MemoryLibraryRecord:
        if memory_id.startswith("snapshot:"):
            return _record_from_snapshot(self.snapshot_store.delete(memory_id.removeprefix("snapshot:")))
        if memory_id.startswith("integration:"):
            return _record_from_integration(self.integration_store.delete_record(memory_id.removeprefix("integration:")))
        raise KeyError(memory_id)

    def _update_snapshot(self, snapshot_id: str, update: MemoryLibraryUpdate) -> MemoryLibraryRecord:
        snapshot = self.snapshot_store.get(snapshot_id)
        metadata = dict(snapshot.metadata)
        metadata["updated_at"] = _now()
        metadata["updated_by"] = "memory_library"
        updated = snapshot.model_copy(
            update={
                "title": update.title if update.title is not None else snapshot.title,
                "raw_text": update.text if update.text is not None else snapshot.raw_text,
                "summary": update.summary if update.summary is not None else snapshot.summary,
                "tags": update.tags if update.tags is not None else snapshot.tags,
                "metadata": metadata,
            }
        )
        self.snapshot_store.save(updated)
        return _record_from_snapshot(updated)

    def _update_integration(self, raw_memory_id: str, update: MemoryLibraryUpdate) -> MemoryLibraryRecord:
        record = self.integration_store.get_record(raw_memory_id)
        metadata = dict(record.metadata)
        if update.tags is not None:
            metadata["tags"] = list(update.tags)
        if update.summary is not None:
            metadata["summary"] = update.summary
        metadata["updated_by"] = "memory_library"
        updated_at = _now()
        updated = replace(
            record,
            title=update.title if update.title is not None else record.title,
            text=update.text if update.text is not None else record.text,
            updated_at=updated_at,
            metadata=metadata,
        )
        self.integration_store.save_record(updated)
        return _record_from_integration(updated)


def _record_from_snapshot(snapshot: MemorySnapshot) -> MemoryLibraryRecord:
    metadata = dict(snapshot.metadata)
    source_type = str(metadata.get("source_type") or snapshot.capture_method or "snapshot")
    updated_at = str(metadata.get("updated_at") or snapshot.created_at)
    return MemoryLibraryRecord(
        memory_id=f"snapshot:{snapshot.id}",
        store="snapshot",
        source_id=snapshot.source_provider,
        source_type=source_type,
        title=snapshot.title,
        text=snapshot.raw_text,
        summary=snapshot.summary,
        tags=list(snapshot.tags),
        created_at=snapshot.created_at,
        updated_at=updated_at,
        collected_at=snapshot.created_at,
        provenance=str(metadata.get("provenance") or snapshot.capture_method),
        metadata=metadata,
    )


def _record_from_integration(record: IntegrationMemoryRecord) -> MemoryLibraryRecord:
    metadata = dict(record.metadata)
    tags = metadata.get("tags", [])
    # Prefer metadata.summary; fall back to first meaningful line of text
    summary = str(metadata.get("summary") or "")
    if not summary:
        # Skip heading lines (#, ##) and metadata-table lines when deriving summary
        for line in record.text.split("\n"):
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or stripped.startswith("|") or stripped.startswith(">"):
                continue
            summary = stripped
            break
    if not summary:
        summary = record.title
    return MemoryLibraryRecord(
        memory_id=f"integration:{record.memory_id}",
        store="integration",
        source_id=record.source_id,
        source_type=record.source_type,
        title=record.title,
        text=record.text,
        summary=summary,
        tags=[str(tag) for tag in tags] if isinstance(tags, list) else [],
        created_at=record.created_at,
        updated_at=record.updated_at,
        collected_at=record.collected_at,
        url=record.url,
        provenance=record.provenance,
        metadata=metadata,
    )


def _timestamp_key(record: MemoryLibraryRecord) -> str:
    return record.updated_at or record.collected_at or record.created_at or ""


def _first_line(value: str) -> str:
    return value.strip().splitlines()[0] if value.strip() else ""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


__all__ = [
    "MemoryLibrary",
    "MemoryLibraryRecord",
    "MemoryLibrarySource",
    "MemoryLibraryUpdate",
    "MemoryStoreKind",
    "SnapshotNotFoundError",
]
