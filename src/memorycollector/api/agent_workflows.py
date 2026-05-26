from __future__ import annotations

from pathlib import Path
import threading
from typing import Callable

from fastapi import FastAPI, HTTPException, status

from memorycollector.agent_tasks import build_agent_task
from memorycollector.automation.jobs import AutomationJobStore
from memorycollector.connectors.registry import get_connector
from memorycollector.memory_backends import FullSnapshotMemoryBackend
from memorycollector.models import AgentTaskRequest, AutomationJobRequest, BrowserOpenRequest, CaptureRequest, MigrationRequest, OnboardingChecklistRequest, TransferRequest
from memorycollector.onboarding import build_onboarding_checklist
from memorycollector.orchestration.collect_and_inject import migrate_memory
from memorycollector.question_packs import get_question_pack
from memorycollector.storage import JsonSnapshotStore, SnapshotNotFoundError
from memorycollector.transfer import build_transfer_prompt


def register_agent_workflow_routes(
    app: FastAPI,
    *,
    store: JsonSnapshotStore,
    memory_backend: FullSnapshotMemoryBackend,
    job_store: AutomationJobStore,
    web_connector,
    run_jobs_inline: bool,
    runtime_dir: Path,
    run_automation_job: Callable,
) -> None:
    @app.post("/api/agent/tasks")
    def create_agent_task(request: AgentTaskRequest) -> dict[str, object]:
        try:
            return build_agent_task(
                request.source_provider,
                request.target_providers,
                question_pack_id=request.question_pack_id,
            )
        except KeyError as error:
            raise HTTPException(status_code=404, detail="Question pack not found") from error

    @app.post("/api/onboarding/checklist")
    def create_onboarding_checklist(request: OnboardingChecklistRequest) -> dict[str, object]:
        return build_onboarding_checklist(
            request.source_provider,
            request.target_providers,
            endpoint=request.endpoint,
            store_path=request.store_path,
            raw_dir=request.raw_dir,
            transport=request.transport,
        )

    @app.post("/api/captures", status_code=status.HTTP_201_CREATED)
    def create_capture(request: CaptureRequest) -> dict[str, dict]:
        connector = get_connector(request.capture_method)
        snapshot = connector.capture(request)
        store.save(snapshot)
        return {"snapshot": snapshot.model_dump(mode="json")}

    @app.get("/api/snapshots")
    def list_snapshots() -> dict[str, list[dict]]:
        return {"snapshots": [snapshot.model_dump(mode="json") for snapshot in store.list()]}

    @app.get("/api/snapshots/{snapshot_id}")
    def get_snapshot(snapshot_id: str) -> dict[str, dict]:
        try:
            snapshot = store.get(snapshot_id)
        except SnapshotNotFoundError as error:
            raise HTTPException(status_code=404, detail="Snapshot not found") from error
        return {"snapshot": snapshot.model_dump(mode="json")}

    @app.get("/api/memory/records")
    def list_memory_records(source_provider: str | None = None) -> dict[str, list[dict]]:
        records = memory_backend.list_records(source_provider=source_provider)  # type: ignore[arg-type]
        return {"records": [record.as_dict() for record in records]}

    @app.get("/api/memory/records/{snapshot_id}")
    def get_memory_record(snapshot_id: str) -> dict[str, dict]:
        try:
            record = memory_backend.get_record(snapshot_id)
        except SnapshotNotFoundError as error:
            raise HTTPException(status_code=404, detail="Memory record not found") from error
        return {"record": record.as_dict()}

    @app.post("/api/transfer")
    def transfer(request: TransferRequest) -> dict[str, str]:
        snapshots = []
        try:
            for snapshot_id in request.snapshot_ids:
                snapshots.append(store.get(snapshot_id))
        except SnapshotNotFoundError as error:
            raise HTTPException(status_code=404, detail="Snapshot not found") from error
        try:
            prompt = build_transfer_prompt(request.target_provider, snapshots)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {"prompt": prompt}

    @app.post("/api/browser/open")
    def open_browser(request: BrowserOpenRequest) -> dict:
        try:
            return web_connector.open_provider(request.provider_id)
        except RuntimeError as error:
            raise HTTPException(status_code=500, detail=str(error)) from error

    @app.post("/api/browser/inject")
    def inject_browser_prompt(request: TransferRequest) -> dict:
        snapshots = []
        try:
            for snapshot_id in request.snapshot_ids:
                snapshots.append(store.get(snapshot_id))
        except SnapshotNotFoundError as error:
            raise HTTPException(status_code=404, detail="Snapshot not found") from error
        try:
            prompt = build_transfer_prompt(request.target_provider, snapshots)
            return web_connector.inject_prompt(request.target_provider, prompt)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except RuntimeError as error:
            raise HTTPException(status_code=500, detail=str(error)) from error

    @app.post("/api/automation/jobs", status_code=status.HTTP_201_CREATED)
    def start_automation_job(request: AutomationJobRequest) -> dict[str, dict]:
        try:
            pack = get_question_pack(request.provider_id, request.question_pack_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail="Question pack not found") from error

        job = job_store.create(
            provider_id=request.provider_id,
            question_pack_id=pack.id,
            total_questions=len(pack.questions),
        )
        job_store.mark_running(job.id)
        if run_jobs_inline:
            job = run_automation_job(job_store, store, web_connector, job.id, request.provider_id, pack)
        else:
            threading.Thread(
                target=run_automation_job,
                args=(job_store, store, web_connector, job.id, request.provider_id, pack),
                daemon=True,
            ).start()
            job = job_store.get(job.id)
        return {"job": job.model_dump(mode="json")}

    @app.post("/api/migrations", status_code=status.HTTP_201_CREATED)
    def start_migration(request: MigrationRequest) -> dict[str, object]:
        try:
            result = migrate_memory(
                source_provider=request.source_provider,
                target_providers=request.target_providers,
                question_pack_id=request.question_pack_id,
                store_path=store.store_path,
                profile_dir=runtime_dir / "browser-profile",
                connector=web_connector,
            )
        except KeyError as error:
            raise HTTPException(status_code=404, detail="Question pack not found") from error
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except RuntimeError as error:
            raise HTTPException(status_code=500, detail=str(error)) from error
        return {
            "snapshot": result["snapshot"].model_dump(mode="json"),
            "targets": result["targets"],
        }

    @app.get("/api/automation/jobs/{job_id}")
    def get_automation_job(job_id: str) -> dict[str, dict]:
        try:
            job = job_store.get(job_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail="Automation job not found") from error
        return {"job": job.model_dump(mode="json")}
