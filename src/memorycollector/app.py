from __future__ import annotations

from pathlib import Path
import inspect
import os
import threading
import time

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from memorycollector.api.agent_workflows import register_agent_workflow_routes
from memorycollector.api.catalog import register_catalog_routes
from memorycollector.api.integrations import register_integration_routes
from memorycollector.api.memory_library import register_memory_library_routes
from memorycollector.automation.collector import build_snapshot_from_automation, validate_complete_responses
from memorycollector.automation.jobs import AutomationJobStore
from memorycollector.connectors.web import WebAutomationConnector
from memorycollector.integration_memory import JsonIntegrationMemoryStore
from memorycollector.integrations import DEFAULT_INTEGRATION_REGISTRY as _DEFAULT_INTEGRATION_REGISTRY
from memorycollector.memory_backends import FullSnapshotMemoryBackend
from memorycollector.memory_library import MemoryLibrary
from memorycollector.storage import JsonSnapshotStore


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STORE_PATH = PROJECT_ROOT / "data" / "memory_store.json"
STATIC_DIR = PROJECT_ROOT / "static"
RUNTIME_DIR = PROJECT_ROOT / "runtime"
TRUSTED_BROWSER_ORIGINS = [
    "https://chatgpt.com",
    "https://chat.openai.com",
    "https://gemini.google.com",
    "https://chat.deepseek.com",
]
DEFAULT_INTEGRATION_REGISTRY = _DEFAULT_INTEGRATION_REGISTRY


def create_app(
    store_path: Path | str | None = None,
    integration_store_path: Path | str | None = None,
    mount_static: bool = True,
    automation_connector=None,
    enable_shutdown: bool = True,
    run_jobs_inline: bool = True,
) -> FastAPI:
    app = FastAPI(title="MemoryCollector", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=TRUSTED_BROWSER_ORIGINS,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["content-type"],
    )

    store = JsonSnapshotStore(store_path or DEFAULT_STORE_PATH)
    integration_memory_store = JsonIntegrationMemoryStore(integration_store_path or Path(store.store_path).with_name("integration_memory_store.json"))
    memory_library = MemoryLibrary(store, integration_memory_store)
    memory_backend = FullSnapshotMemoryBackend(store)
    job_store = AutomationJobStore()
    web_connector = automation_connector or WebAutomationConnector(RUNTIME_DIR / "browser-profile")

    register_catalog_routes(app)
    register_integration_routes(app, integration_memory_store)
    register_memory_library_routes(app, memory_library)
    register_agent_workflow_routes(
        app,
        store=store,
        memory_backend=memory_backend,
        job_store=job_store,
        web_connector=web_connector,
        run_jobs_inline=run_jobs_inline,
        runtime_dir=RUNTIME_DIR,
        run_automation_job=_run_automation_job,
    )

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


app = create_app(run_jobs_inline=False)


def main() -> None:
    import uvicorn

    uvicorn.run("memorycollector.app:app", host="127.0.0.1", port=8766, reload=False)


if __name__ == "__main__":
    main()
