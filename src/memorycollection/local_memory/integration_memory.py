from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path

from memorycollection.integrations.base import IntegrationRecord


@dataclass(frozen=True)
class IntegrationMemoryRecord:
    memory_id: str
    source_id: str
    record_id: str
    title: str
    text: str
    created_at: str
    updated_at: str
    collected_at: str
    url: str = ""
    source_type: str = "integration"
    provenance: str = "integration_collect"
    metadata: dict[str, object] = field(default_factory=dict)

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def normalize_integration_record(record: IntegrationRecord, *, collected_at: str | None = None) -> IntegrationMemoryRecord:
    metadata = dict(record.metadata)
    normalized_collected_at = collected_at or str(metadata.get("collected_at") or _now())
    updated_at = str(metadata.get("updated_at") or record.created_at or normalized_collected_at)
    return IntegrationMemoryRecord(
        memory_id=f"{record.source_id}:{record.record_id}",
        source_id=record.source_id,
        record_id=record.record_id,
        title=record.title,
        text=record.text,
        created_at=record.created_at,
        updated_at=updated_at,
        collected_at=normalized_collected_at,
        url=record.url,
        source_type=str(metadata.get("source_type") or metadata.get("collection_kind") or "integration"),
        provenance=str(metadata.get("provenance") or metadata.get("mcp_tool") or "integration_collect"),
        metadata=metadata,
    )


class JsonIntegrationMemoryStore:
    def __init__(self, store_path: str | Path):
        self.store_path = Path(store_path)

    def upsert_records(
        self,
        records: list[IntegrationRecord],
        *,
        collected_at: str | None = None,
    ) -> list[IntegrationMemoryRecord]:
        existing = {record.memory_id: record for record in self.list_records()}
        normalized = [normalize_integration_record(record, collected_at=collected_at) for record in records]
        for record in normalized:
            current = existing.get(record.memory_id)
            if current is None or _timestamp_key(record.updated_at, record.collected_at) >= _timestamp_key(current.updated_at, current.collected_at):
                existing[record.memory_id] = record
        self._write(list(existing.values()))
        return normalized

    def upsert_consolidated_record(
        self,
        record: IntegrationRecord,
        *,
        collected_at: str | None = None,
        remove_raw: bool = False,
    ) -> IntegrationMemoryRecord:
        """Upsert a single consolidated memory record. By default, existing records are
        **preserved** — nothing is ever deleted automatically.

        When *remove_raw* is explicitly set to True, existing records for the same ``source_id``
        whose ``source_type`` does **not** end with ``_consolidated_memory`` are removed.
        Consolidated records for different queries (different ``memory_id``) are always preserved.
        """
        existing = self.list_records()
        kept: list[IntegrationMemoryRecord] = []
        for rec in existing:
            if rec.source_id != record.source_id:
                kept.append(rec)
                continue
            if remove_raw and not rec.source_type.endswith("_consolidated_memory"):
                continue
            kept.append(rec)
        normalized = normalize_integration_record(record, collected_at=collected_at)
        replaced = False
        for index, rec in enumerate(kept):
            if rec.memory_id == normalized.memory_id:
                kept[index] = normalized
                replaced = True
                break
        if not replaced:
            kept.append(normalized)
        self._write(kept)
        return normalized

    def list_records(self, *, source_id: str | None = None) -> list[IntegrationMemoryRecord]:
        records = self._load()
        if source_id:
            records = [record for record in records if record.source_id == source_id]
        return sorted(records, key=lambda record: (record.updated_at, record.collected_at, record.memory_id), reverse=True)

    def get_record(self, memory_id: str) -> IntegrationMemoryRecord:
        for record in self._load():
            if record.memory_id == memory_id:
                return record
        raise KeyError(memory_id)

    def save_record(self, record: IntegrationMemoryRecord) -> IntegrationMemoryRecord:
        records = self._load()
        replaced = False
        for index, current in enumerate(records):
            if current.memory_id == record.memory_id:
                records[index] = record
                replaced = True
                break
        if not replaced:
            records.append(record)
        self._write(records)
        return record

    def delete_record(self, memory_id: str) -> IntegrationMemoryRecord:
        records = self._load()
        kept: list[IntegrationMemoryRecord] = []
        deleted: IntegrationMemoryRecord | None = None
        for record in records:
            if record.memory_id == memory_id and deleted is None:
                deleted = record
                continue
            kept.append(record)
        if deleted is None:
            raise KeyError(memory_id)
        self._write(kept)
        return deleted

    def _load(self) -> list[IntegrationMemoryRecord]:
        if not self.store_path.exists():
            return []
        data = json.loads(self.store_path.read_text(encoding="utf-8"))
        records = data.get("records", []) if isinstance(data, dict) else []
        return [IntegrationMemoryRecord(**record) for record in records if isinstance(record, dict)]

    def _write(self, records: list[IntegrationMemoryRecord]) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        # Atomic write with backup: never lose data on a crash or partial overwrite.
        payload = {"records": [record.as_dict() for record in records]}
        json_text = json.dumps(payload, ensure_ascii=False, indent=2)
        tmp_path = self.store_path.with_suffix(".tmp")
        bak_path = self.store_path.with_suffix(".bak")
        # 1. Write to a temp file first
        tmp_path.write_text(json_text, encoding="utf-8")
        # 2. If the real file exists, keep a backup before overwriting
        if self.store_path.exists():
            try:
                bak_path.write_text(self.store_path.read_text(encoding="utf-8"), encoding="utf-8")
            except Exception:
                pass
        # 3. Atomic rename (on same filesystem this is atomic)
        tmp_path.replace(self.store_path)


def _timestamp_key(updated_at: str, collected_at: str) -> tuple[str, str]:
    return (updated_at or "", collected_at or "")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
