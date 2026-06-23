from __future__ import annotations

from datetime import datetime, timezone
import threading
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, computed_field

from memorycollection.models import ProviderId


AutomationJobStatus = Literal["queued", "running", "waiting_for_login", "completed", "failed"]
AutomationTurnStatus = Literal["completed", "failed"]


class AutomationResponse(BaseModel):
    question_id: str
    question_text: str
    answer_text: str
    status: AutomationTurnStatus
    error: str | None = None
    captured_at: str | None = None


class AutomationJob(BaseModel):
    id: str
    provider_id: ProviderId
    question_pack_id: str
    status: AutomationJobStatus
    total_questions: int
    completed_questions: int = 0
    active_question_id: str | None = None
    active_round: int | None = None
    stage_detail: str = ""
    completed_question_ids: list[str] = Field(default_factory=list, exclude=True)
    responses: list[AutomationResponse] = Field(default_factory=list)
    snapshot_id: str | None = None
    error: str | None = None
    created_at: str
    updated_at: str

    @computed_field
    @property
    def progress(self) -> dict[str, int | str]:
        total = max(self.total_questions, 0)
        completed = min(max(self.completed_questions, 0), total) if total else 0
        if self.status == "completed":
            percent = 100
        elif total == 0:
            percent = 0
        else:
            percent = min(99, round((completed / total) * 100))
        return {
            "percent": percent,
            "stage": self.status,
            "label": _progress_label(self.status, completed, total, self.stage_detail),
            "completed": completed,
            "total": total,
        }


class AutomationJobStore:
    def __init__(self):
        self._jobs: dict[str, AutomationJob] = {}
        self._lock = threading.RLock()

    def create(self, provider_id: ProviderId, question_pack_id: str, total_questions: int) -> AutomationJob:
        timestamp = _now()
        job = AutomationJob(
            id=str(uuid4()),
            provider_id=provider_id,
            question_pack_id=question_pack_id,
            status="queued",
            total_questions=total_questions,
            created_at=timestamp,
            updated_at=timestamp,
        )
        with self._lock:
            self._jobs[job.id] = job
            return job

    def get(self, job_id: str) -> AutomationJob:
        with self._lock:
            return self._jobs[job_id]

    def mark_running(self, job_id: str) -> AutomationJob:
        job = self.get(job_id).model_copy(update={"status": "running", "updated_at": _now()})
        with self._lock:
            self._jobs[job_id] = job
            return job

    def mark_waiting_for_login(self, job_id: str, error: str | None = None) -> AutomationJob:
        job = self.get(job_id).model_copy(
            update={"status": "waiting_for_login", "error": error, "updated_at": _now()}
        )
        with self._lock:
            self._jobs[job_id] = job
            return job

    def add_response(self, job_id: str, response: AutomationResponse) -> AutomationJob:
        current = self.get(job_id)
        responses = [*current.responses, response]
        completed_question_ids = _completed_question_ids(responses)
        job = current.model_copy(
            update={
                "responses": responses,
                "completed_questions": len(completed_question_ids),
                "completed_question_ids": completed_question_ids,
                "updated_at": _now(),
            }
        )
        with self._lock:
            self._jobs[job_id] = job
            return job

    def record_progress(self, job_id: str, event: dict[str, object]) -> AutomationJob:
        current = self.get(job_id)
        question_id = str(event.get("question_id") or "")
        completed_question_ids = list(current.completed_question_ids)
        if event.get("status") == "completed" and question_id and question_id not in completed_question_ids:
            completed_question_ids.append(question_id)
        job = current.model_copy(
            update={
                "active_question_id": question_id or current.active_question_id,
                "active_round": int(event.get("round") or current.active_round or 1),
                "stage_detail": _event_detail(event),
                "completed_questions": len(completed_question_ids),
                "completed_question_ids": completed_question_ids,
                "updated_at": _now(),
            }
        )
        with self._lock:
            self._jobs[job_id] = job
            return job

    def mark_completed(self, job_id: str, snapshot_id: str | None = None) -> AutomationJob:
        current = self.get(job_id)
        job = current.model_copy(
            update={
                "status": "completed",
                "snapshot_id": snapshot_id,
                "completed_questions": current.total_questions,
                "stage_detail": "",
                "updated_at": _now(),
            }
        )
        with self._lock:
            self._jobs[job_id] = job
            return job

    def mark_failed(self, job_id: str, error: str) -> AutomationJob:
        job = self.get(job_id).model_copy(
            update={"status": "failed", "error": error, "updated_at": _now()}
        )
        with self._lock:
            self._jobs[job_id] = job
            return job


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _completed_question_ids(responses: list[AutomationResponse]) -> list[str]:
    question_ids: list[str] = []
    for response in responses:
        if response.status != "completed":
            continue
        if response.question_id not in question_ids:
            question_ids.append(response.question_id)
    return question_ids


def _event_detail(event: dict[str, object]) -> str:
    status = str(event.get("status") or "")
    question_id = str(event.get("question_id") or "")
    if not question_id:
        return status
    return f"{status}: {question_id}"


def _progress_label(status: AutomationJobStatus, completed: int, total: int, detail: str) -> str:
    if status == "completed":
        return "Completed"
    if status == "failed":
        return "Failed"
    if status == "waiting_for_login":
        return "Waiting for login"
    if status == "queued":
        return "Queued"
    if detail:
        return detail
    if total <= 0:
        return "Running"
    current = completed if completed > 0 else 1
    return f"Collecting question {current} of {total}"
