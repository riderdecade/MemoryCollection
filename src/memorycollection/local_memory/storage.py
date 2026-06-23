from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from memorycollection.models import MemorySnapshot


class SnapshotNotFoundError(KeyError):
    """Raised when a snapshot ID does not exist in the local store."""


class JsonSnapshotStore:
    def __init__(self, store_path: Path | str):
        self.store_path = Path(store_path)

    def save(self, snapshot: MemorySnapshot) -> MemorySnapshot:
        snapshots = self._load()
        replaced = False
        for index, current in enumerate(snapshots):
            if current.id == snapshot.id:
                snapshots[index] = snapshot
                replaced = True
                break
        if not replaced:
            snapshots.append(snapshot)
        self._write(snapshots)
        return snapshot

    def list(self) -> list[MemorySnapshot]:
        return sorted(self._load(), key=lambda snapshot: snapshot.created_at, reverse=True)

    def get(self, snapshot_id: str) -> MemorySnapshot:
        for snapshot in self._load():
            if snapshot.id == snapshot_id:
                return snapshot
        raise SnapshotNotFoundError(snapshot_id)

    def delete(self, snapshot_id: str) -> MemorySnapshot:
        snapshots = self._load()
        kept: list[MemorySnapshot] = []
        deleted: MemorySnapshot | None = None
        for snapshot in snapshots:
            if snapshot.id == snapshot_id and deleted is None:
                deleted = snapshot
                continue
            kept.append(snapshot)
        if deleted is None:
            raise SnapshotNotFoundError(snapshot_id)
        self._write(kept)
        return deleted

    def latest_for_source_provider(self, source_provider: str) -> MemorySnapshot | None:
        snapshots = [snapshot for snapshot in self._load() if snapshot.source_provider == source_provider]
        if not snapshots:
            return None
        return max(snapshots, key=lambda snapshot: _parse_snapshot_datetime(snapshot.created_at))

    def _load(self) -> list[MemorySnapshot]:
        if not self.store_path.exists():
            return []
        try:
            data = json.loads(self.store_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            backup_path = self.store_path.with_suffix(self.store_path.suffix + ".corrupt.bak")
            self.store_path.replace(backup_path)
            return []
        snapshots = data.get("snapshots", []) if isinstance(data, dict) else []
        return [MemorySnapshot.model_validate(item) for item in snapshots]

    def _write(self, snapshots: list[MemorySnapshot]) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "snapshots": [snapshot.model_dump(mode="json") for snapshot in snapshots]
        }
        json_text = json.dumps(payload, ensure_ascii=False, indent=2)
        tmp_path = self.store_path.with_suffix(".tmp")
        bak_path = self.store_path.with_suffix(".bak")
        # Atomic write with backup: tmp → bak old → atomic replace
        tmp_path.write_text(json_text, encoding="utf-8")
        if self.store_path.exists():
            try:
                bak_path.write_text(self.store_path.read_text(encoding="utf-8"), encoding="utf-8")
            except Exception:
                pass
        tmp_path.replace(self.store_path)


def _parse_snapshot_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
