from __future__ import annotations

from pathlib import Path
import inspect
import os
import threading
import time

from fastapi import FastAPI, HTTPException, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from memorycollector.api.memory_library import register_memory_library_routes
from memorycollector.agent_tasks import build_agent_task
from memorycollector.automation.collector import build_snapshot_from_automation, validate_complete_responses
from memorycollector.automation.jobs import AutomationJobStore
from memorycollector.connectors.registry import get_connector, list_providers
from memorycollector.connectors.web import WebAutomationConnector
from memorycollector.integration_memory import JsonIntegrationMemoryStore
from memorycollector.integrations import DEFAULT_INTEGRATION_REGISTRY
from memorycollector.integrations.diagnostics import probe_integration_connector
from memorycollector.local_env import load_local_env, upsert_local_env_values
from memorycollector.memory_library import MemoryLibrary
from memorycollector.memory_backends import FullSnapshotMemoryBackend
from memorycollector.models import AgentTaskRequest, AutomationJobRequest, BrowserOpenRequest, CaptureRequest, IntegrationCollectRequest, IntegrationLinkUpdateRequest, MigrationRequest, OnboardingChecklistRequest, TransferRequest
from memorycollector.onboarding import build_onboarding_checklist
from memorycollector.orchestration.collect_and_inject import migrate_memory
from memorycollector.question_packs import get_question_pack, list_question_packs
from memorycollector.storage import JsonSnapshotStore, SnapshotNotFoundError
from memorycollector.transfer import build_transfer_prompt


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STORE_PATH = PROJECT_ROOT / "data" / "memory_store.json"
DEFAULT_INTEGRATION_STORE_PATH = DEFAULT_STORE_PATH.with_name("integration_memory_store.json")
STATIC_DIR = PROJECT_ROOT / "static"
RUNTIME_DIR = PROJECT_ROOT / "runtime"
TRUSTED_BROWSER_ORIGINS = [
    "https://chatgpt.com",
    "https://chat.openai.com",
    "https://gemini.google.com",
    "https://chat.deepseek.com",
]


def _linkable_connector_or_404(connector_id: str):
    try:
        connector = DEFAULT_INTEGRATION_REGISTRY.get(connector_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Integration connector not found") from error
    credential_env_key = getattr(connector, "credential_env_key", "")
    if not credential_env_key:
        raise HTTPException(status_code=404, detail="Integration link settings not supported")
    return connector


def _mask_secret(secret: str) -> str:
    if len(secret) <= 4:
        return "***"
    return f"***{secret[-4:]}"


def create_app(
    store_path: Path | str | None = None,
    mount_static: bool = True,
    automation_connector=None,
    enable_shutdown: bool = True,
    run_jobs_inline: bool = True,
) -> FastAPI:
    app = FastAPI(title="MemoryCollector", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=TRUSTED_BROWSER_ORIGINS,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["content-type"],
    )
    resolved_store_path = Path(store_path or DEFAULT_STORE_PATH)
    store = JsonSnapshotStore(resolved_store_path)
    integration_store = JsonIntegrationMemoryStore(resolved_store_path.with_name("integration_memory_store.json"))
    memory_backend = FullSnapshotMemoryBackend(store)
    memory_library = MemoryLibrary(store, integration_store)
    job_store = AutomationJobStore()
    web_connector = automation_connector or WebAutomationConnector(RUNTIME_DIR / "browser-profile")
    register_memory_library_routes(app, memory_library)

    @app.get("/api/health")
    def health() -> dict[str, bool | str]:
        return {"ok": True, "name": "MemoryCollector"}

    @app.get("/api/providers")
    def providers() -> dict[str, list[dict]]:
        return {"providers": [provider.model_dump(mode="json") for provider in list_providers()]}

    @app.get("/api/question-packs")
    def question_packs() -> dict[str, list[dict]]:
        return {"question_packs": [pack.model_dump(mode="json") for pack in list_question_packs()]}

    @app.get("/api/integrations")
    def integrations() -> dict[str, list[dict]]:
        return {"integrations": DEFAULT_INTEGRATION_REGISTRY.list_metadata()}

    @app.get("/api/integrations/{connector_id}/link")
    def integration_link(connector_id: str) -> dict[str, object]:
        connector = _linkable_connector_or_404(connector_id)
        credential_env_key = getattr(connector, "credential_env_key")
        loaded_values = load_local_env(environ={})
        secret = str(loaded_values.get(credential_env_key) or os.environ.get(credential_env_key) or "")
        return {
            "connector_id": connector_id,
            "display_name": connector.display_name,
            "secret_env_key": credential_env_key,
            "secret_label": getattr(connector, "credential_label", credential_env_key),
            "secret_present": bool(secret),
            "masked_value": _mask_secret(secret) if secret else "",
        }

    @app.put("/api/integrations/{connector_id}/link")
    def update_integration_link(connector_id: str, request: IntegrationLinkUpdateRequest) -> dict[str, object]:
        connector = _linkable_connector_or_404(connector_id)
        credential_env_key = getattr(connector, "credential_env_key")
        env_path = upsert_local_env_values({credential_env_key: request.token})
        return {
            "ok": True,
            "connector_id": connector_id,
            "secret_env_key": credential_env_key,
            "env_path": str(env_path),
        }

    @app.post("/api/integrations/{connector_id}/probe")
    def probe_integration(connector_id: str) -> dict[str, object]:
        try:
            DEFAULT_INTEGRATION_REGISTRY.get(connector_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail="Integration connector not found") from error
        return {"connector_id": connector_id, "probe": probe_integration_connector(connector_id).as_dict()}

    @app.post("/api/integrations/{connector_id}/collect")
    def collect_integration(connector_id: str, request: IntegrationCollectRequest) -> dict[str, object]:
        try:
            connector = DEFAULT_INTEGRATION_REGISTRY.get(connector_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail="Integration connector not found") from error
        records = connector.collect(query=request.query)
        saved_count = 0
        if request.save:
            saved_count = len(integration_store.upsert_records(records))
        return {"connector_id": connector_id, "records": [record.as_dict() for record in records], "saved_count": saved_count}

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
            job = _run_automation_job(job_store, store, web_connector, job.id, request.provider_id, pack)
        else:
            threading.Thread(
                target=_run_automation_job,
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
                profile_dir=RUNTIME_DIR / "browser-profile",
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

    @app.post("/api/service/shutdown")
    def shutdown_service() -> dict[str, bool | str]:
        if enable_shutdown:
            threading.Thread(target=_delayed_exit, daemon=True).start()
        return {"ok": True, "message": "Shutdown requested"}

    if mount_static and STATIC_DIR.exists():
        app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    else:
        @app.get("/")
        def root() -> Response:
            return Response("MemoryCollector API is running.", media_type="text/plain")

    return app


def _delayed_exit() -> None:
    time.sleep(0.35)
    os._exit(0)


app = create_app(run_jobs_inline=False)


def _run_automation_job(job_store, store, web_connector, job_id: str, provider_id: str, pack):
    try:
        responses = _collect_question_pack_with_progress(
            web_connector,
            provider_id,
            pack.questions,
            progress_callback=lambda event: job_store.record_progress(job_id, event),
        )
        for response in responses:
            job_store.add_response(job_id, response)
        validate_complete_responses(pack.questions, responses)
        snapshot = build_snapshot_from_automation(provider_id, pack.id, responses)
        store.save(snapshot)
        return job_store.mark_completed(job_id, snapshot_id=snapshot.id)
    except ValueError as error:
        return job_store.mark_failed(job_id, str(error))
    except RuntimeError as error:
        return job_store.mark_waiting_for_login(job_id, str(error))
    except Exception as error:
        return job_store.mark_failed(job_id, f"{type(error).__name__}: {error}")


def _collect_question_pack_with_progress(web_connector, provider_id: str, questions: list, *, progress_callback):
    parameters = inspect.signature(web_connector.collect_question_pack).parameters
    if "progress_callback" in parameters:
        return web_connector.collect_question_pack(provider_id, questions, progress_callback=progress_callback)
    return web_connector.collect_question_pack(provider_id, questions)


def main() -> None:
    import uvicorn

    uvicorn.run("memorycollector.app:app", host="127.0.0.1", port=8766, reload=False)


if __name__ == "__main__":
    main()
