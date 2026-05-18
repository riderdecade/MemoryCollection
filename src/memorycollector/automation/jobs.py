from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from memorycollector.models import ProviderId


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
    responses: list[AutomationResponse] = Field(default_factory=list)
    snapshot_id: str | None = None
    error: str | None = None
    created_at: str
    updated_at: str


class AutomationJobStore:
    def __init__(self):
        self._jobs: dict[str, AutomationJob] = {}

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
        self._jobs[job.id] = job
        return job

    def get(self, job_id: str) -> AutomationJob:
        return self._jobs[job_id]

    def mark_running(self, job_id: str) -> AutomationJob:
        job = self.get(job_id).model_copy(update={"status": "running", "updated_at": _now()})
        self._jobs[job_id] = job
        return job

    def mark_waiting_for_login(self, job_id: str, error: str | None = None) -> AutomationJob:
        job = self.get(job_id).model_copy(
            update={"status": "waiting_for_login", "error": error, "updated_at": _now()}
        )
        self._jobs[job_id] = job
        return job

    def add_response(self, job_id: str, response: AutomationResponse) -> AutomationJob:
        current = self.get(job_id)
        responses = [*current.responses, response]
        completed_questions = sum(1 for item in responses if item.status == "completed")
        job = current.model_copy(
            update={
                "responses": responses,
                "completed_questions": completed_questions,
                "updated_at": _now(),
            }
        )
        self._jobs[job_id] = job
        return job

    def mark_completed(self, job_id: str, snapshot_id: str | None = None) -> AutomationJob:
        job = self.get(job_id).model_copy(
            update={"status": "completed", "snapshot_id": snapshot_id, "updated_at": _now()}
        )
        self._jobs[job_id] = job
        return job

    def mark_failed(self, job_id: str, error: str) -> AutomationJob:
        job = self.get(job_id).model_copy(
            update={"status": "failed", "error": error, "updated_at": _now()}
        )
        self._jobs[job_id] = job
        return job


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
