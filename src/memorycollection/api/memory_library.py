from __future__ import annotations

from fastapi import FastAPI, HTTPException

from memorycollection.memory_library import MemoryLibrary, MemoryLibraryUpdate
from memorycollection.models import MemoryLibraryUpdateRequest
from memorycollection.storage import SnapshotNotFoundError


def register_memory_library_routes(app: FastAPI, memory_library: MemoryLibrary) -> None:
    @app.get("/api/memory-library/sources")
    def list_memory_library_sources() -> dict[str, list[dict]]:
        return {"sources": [source.as_dict() for source in memory_library.list_sources()]}

    @app.get("/api/memory-library/records")
    def list_memory_library_records(
        source_id: str | None = None,
        source_type: str | None = None,
        store: str | None = None,
        include_metadata: bool = False,
        include_text: bool = False,
    ) -> dict[str, list[dict]]:
        if store not in (None, "snapshot", "integration"):
            raise HTTPException(status_code=400, detail="store must be snapshot or integration")
        records = memory_library.list_records(source_id=source_id, source_type=source_type, store=store)  # type: ignore[arg-type]
        return {
            "records": [
                record.as_dict(include_metadata=include_metadata, include_text=include_text)
                for record in records
            ]
        }

    @app.get("/api/memory-library/records/{memory_id:path}")
    def get_memory_library_record(memory_id: str) -> dict[str, dict]:
        try:
            record = memory_library.get_record(memory_id)
        except (SnapshotNotFoundError, KeyError) as error:
            raise HTTPException(status_code=404, detail="Memory record not found") from error
        return {"record": record.as_dict()}

    @app.patch("/api/memory-library/records/{memory_id:path}")
    def update_memory_library_record(memory_id: str, request: MemoryLibraryUpdateRequest) -> dict[str, dict]:
        try:
            record = memory_library.update_record(
                memory_id,
                MemoryLibraryUpdate(title=request.title, text=request.text, summary=request.summary, tags=request.tags),
            )
        except (SnapshotNotFoundError, KeyError) as error:
            raise HTTPException(status_code=404, detail="Memory record not found") from error
        return {"record": record.as_dict()}

    @app.delete("/api/memory-library/records/{memory_id:path}")
    def delete_memory_library_record(memory_id: str) -> dict[str, dict]:
        try:
            record = memory_library.delete_record(memory_id)
        except (SnapshotNotFoundError, KeyError) as error:
            raise HTTPException(status_code=404, detail="Memory record not found") from error
        return {"deleted": record.as_dict()}
