from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from memorycollection.models import CaptureRequest, MemorySnapshot
from memorycollection.transfer import provider_name


class ManualPasteConnector:
    connector_id = "manual_paste"
    display_name = "Manual paste"

    def capture(self, request: CaptureRequest) -> MemorySnapshot:
        raw_text = request.raw_text.strip()
        summary = _summarize(raw_text)
        source_name = provider_name(request.source_provider)
        return MemorySnapshot(
            id=str(uuid4()),
            source_provider=request.source_provider,
            capture_method="manual_paste",
            title=request.title or f"{source_name} memory snapshot",
            raw_text=raw_text,
            summary=summary,
            tags=request.tags,
            created_at=datetime.now(timezone.utc).isoformat(),
            metadata={"source_question": request.source_question},
        )


def _summarize(raw_text: str, limit: int = 220) -> str:
    compact = " ".join(raw_text.split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3].rstrip() + "..."