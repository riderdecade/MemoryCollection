from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


class PipelineEventLogger:
    def __init__(self, *, log_file: Path, run_id: str):
        self.log_file = Path(log_file)
        self.run_id = run_id
        self.log_file.parent.mkdir(parents=True, exist_ok=True)

    def emit(
        self,
        stage: str,
        status: str,
        *,
        provider_id: str | None = None,
        message: str = "",
        **details: Any,
    ) -> dict[str, Any]:
        event = {
            "at": datetime.now(timezone.utc).isoformat(),
            "run_id": self.run_id,
            "stage": stage,
            "status": status,
            "provider_id": provider_id,
            "message": message,
            "details": _json_safe(details),
        }
        with self.log_file.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")
        print(_render_event_line(event), flush=True)
        return event


def _render_event_line(event: dict[str, Any]) -> str:
    parts = [
        "pipeline_event",
        f"stage={event.get('stage', '')}",
        f"status={event.get('status', '')}",
    ]
    provider_id = event.get("provider_id")
    if provider_id:
        parts.append(f"provider={provider_id}")
    message = str(event.get("message") or "").replace("\t", " ").replace("\n", " ")
    if message:
        parts.append(f"message={message}")
    details = event.get("details") if isinstance(event.get("details"), dict) else {}
    for key in ("question_id", "round", "elapsed_seconds", "response_chars", "url"):
        value = details.get(key)
        if value not in (None, ""):
            parts.append(f"{key}={_render_field(value)}")
    return "\t".join(parts)


def _render_field(value: Any) -> str:
    return str(value).replace("\t", " ").replace("\n", " ")


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)