from fastapi.testclient import TestClient
import pytest

from memorycollector.app import create_app
from memorycollector.automation.jobs import AutomationResponse


class FakeAutomationConnector:
    def __init__(self):
        self.opened_provider = None
        self.collected_provider = None
        self.injected_provider = None
        self.injected_prompt = None
        self.injected_providers = []

    def open_provider(self, provider_id: str) -> dict:
        self.opened_provider = provider_id
        return {"ok": True, "provider_id": provider_id, "message": "opened"}

    def collect_question_pack(self, provider_id: str, questions: list) -> list[AutomationResponse]:
        self.collected_provider = provider_id
        return [
            AutomationResponse(
                question_id=question.id,
                question_text=question.text,
                answer_text=f"The user provided complete memory context for {question.id}.",
                status="completed",
            )
            for question in questions
        ]

    def inject_prompt(self, provider_id: str, prompt: str) -> dict:
        self.injected_provider = provider_id
        self.injected_prompt = prompt
        self.injected_providers.append(provider_id)
        return {"ok": True, "provider_id": provider_id, "prompt": prompt, "message": "injected"}


def _client(tmp_path, automation_connector=None, integration_store_path=None) -> TestClient:
    app = create_app(
        store_path=tmp_path / "memory_store.json",
        integration_store_path=integration_store_path,
        mount_static=False,
        automation_connector=automation_connector,
        enable_shutdown=False,
    )
    return TestClient(app)


def test_health_endpoint(tmp_path):
    client = _client(tmp_path)

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_cors_preflight_allows_delete_for_memory_library(tmp_path):
    client = _client(tmp_path)

    response = client.options(
        "/api/memory-library/records/snapshot:test-id",
        headers={
            "Origin": "https://chatgpt.com",
            "Access-Control-Request-Method": "DELETE",
        },
    )

    assert response.status_code == 200
    assert "DELETE" in response.headers["access-control-allow-methods"]


def test_providers_include_mainstream_web_models(tmp_path):
    client = _client(tmp_path)

    response = client.get("/api/providers")

    assert response.status_code == 200
    providers = {provider["id"]: provider for provider in response.json()["providers"]}
    assert providers["chatgpt"]["connector_id"] == "manual_paste"
    assert providers["gemini"]["supports_web_automation"] is True
    assert providers["claude"]["memory_question"]
    assert providers["deepseek"]["supports_web_automation"] is True
    assert providers["kimi"]["automation_status"] == "scaffold"
    assert providers["kimi"]["start_url"].startswith("https://")
    assert any(step["id"] == "login" for step in providers["chatgpt"]["onboarding_steps"])


def test_question_packs_endpoint_returns_multi_turn_pack(tmp_path):
    client = _client(tmp_path)

    response = client.get("/api/question-packs")

    assert response.status_code == 200
    packs = {pack["provider_id"]: pack for pack in response.json()["question_packs"]}
    assert len(packs["chatgpt"]["questions"]) >= 6
    assert packs["chatgpt"]["id"] == "full_memory"
    assert len(packs["deepseek"]["questions"]) >= 6


def test_capture_list_and_transfer_flow(tmp_path):
    client = _client(tmp_path)

    capture_response = client.post(
        "/api/captures",
        json={
            "source_provider": "chatgpt",
            "raw_text": "User prefers lightweight Windows demos and extensible connector design.",
            "tags": ["mvp", "windows"],
        },
    )

    assert capture_response.status_code == 201
    snapshot = capture_response.json()["snapshot"]
    assert snapshot["id"]
    assert snapshot["source_provider"] == "chatgpt"
    assert snapshot["summary"] == "User prefers lightweight Windows demos and extensible connector design."

    list_response = client.get("/api/snapshots")

    assert list_response.status_code == 200
    snapshots = list_response.json()["snapshots"]
    assert [item["id"] for item in snapshots] == [snapshot["id"]]

    transfer_response = client.post(
        "/api/transfer",
        json={"target_provider": "gemini", "snapshot_ids": [snapshot["id"]]},
    )

    assert transfer_response.status_code == 200
    prompt = transfer_response.json()["prompt"]
    assert "Target provider: Gemini" in prompt
    assert "Source provider: ChatGPT" in prompt
    assert "extensible connector design" in prompt


def test_memory_records_endpoint_returns_traceable_snapshot_inventory(tmp_path):
    client = _client(tmp_path)

    capture_response = client.post(
        "/api/captures",
        json={
            "source_provider": "chatgpt",
            "raw_text": "User prefers clean open-source setup docs and traceable memory records.",
            "tags": ["open-source"],
        },
    )
    snapshot_id = capture_response.json()["snapshot"]["id"]

    records_response = client.get("/api/memory/records")
    detail_response = client.get(f"/api/memory/records/{snapshot_id}")

    assert records_response.status_code == 200
    records = records_response.json()["records"]
    assert [record["snapshot_id"] for record in records] == [snapshot_id]
    assert records[0]["source_provider"] == "chatgpt"
    assert records[0]["created_at"]
    assert "artifacts" in records[0]

    assert detail_response.status_code == 200
    detail = detail_response.json()["record"]
    assert detail["snapshot_id"] == snapshot_id
    assert detail["trace"]


def test_empty_capture_is_rejected(tmp_path):
    client = _client(tmp_path)

    response = client.post(
        "/api/captures",
        json={"source_provider": "chatgpt", "raw_text": "   "},
    )

    assert response.status_code == 422


def test_browser_open_and_automation_job_flow(tmp_path):
    automation_connector = FakeAutomationConnector()
    client = _client(tmp_path, automation_connector=automation_connector)

    open_response = client.post("/api/browser/open", json={"provider_id": "chatgpt"})

    assert open_response.status_code == 200
    assert automation_connector.opened_provider == "chatgpt"

    job_response = client.post(
        "/api/automation/jobs",
        json={"provider_id": "chatgpt", "question_pack_id": "full_memory"},
    )

    assert job_response.status_code == 201
    job = job_response.json()["job"]
    assert job["status"] == "completed"
    assert job["snapshot_id"]
    assert job["completed_questions"] >= 6
    assert job["progress"]["percent"] == 100
    assert job["progress"]["stage"] == "completed"

    status_response = client.get(f"/api/automation/jobs/{job['id']}")

    assert status_response.status_code == 200
    assert status_response.json()["job"]["snapshot_id"] == job["snapshot_id"]
    assert status_response.json()["job"]["progress"]["label"] == "Completed"

    snapshots_response = client.get("/api/snapshots")
    snapshots = snapshots_response.json()["snapshots"]
    assert any(snapshot["id"] == job["snapshot_id"] for snapshot in snapshots)


def test_browser_inject_uses_saved_snapshot_prompt(tmp_path):
    automation_connector = FakeAutomationConnector()
    client = _client(tmp_path, automation_connector=automation_connector)

    capture_response = client.post(
        "/api/captures",
        json={
            "source_provider": "deepseek",
            "raw_text": "User prefers concise technical communication and wants cross-host migration demos.",
            "tags": ["migration", "deepseek"],
        },
    )
    snapshot_id = capture_response.json()["snapshot"]["id"]

    inject_response = client.post(
        "/api/browser/inject",
        json={"target_provider": "chatgpt", "snapshot_ids": [snapshot_id]},
    )

    assert inject_response.status_code == 200
    payload = inject_response.json()
    assert payload["ok"] is True
    assert payload["provider_id"] == "chatgpt"
    assert automation_connector.injected_provider == "chatgpt"
    assert "user-provided continuity context" in automation_connector.injected_prompt
    assert "cross-host migration demos" in automation_connector.injected_prompt


def test_migration_endpoint_collects_deepseek_and_injects_chatgpt_and_gemini(tmp_path):
    automation_connector = FakeAutomationConnector()
    client = _client(tmp_path, automation_connector=automation_connector)

    response = client.post(
        "/api/migrations",
        json={
            "source_provider": "deepseek",
            "target_providers": ["chatgpt", "gemini"],
            "question_pack_id": "full_memory",
        },
    )

    assert response.status_code == 201
    payload = response.json()
    snapshot = payload["snapshot"]
    targets = payload["targets"]
    assert snapshot["source_provider"] == "deepseek"
    assert snapshot["id"]
    assert [target["provider_id"] for target in targets] == ["chatgpt", "gemini"]
    assert all(target["ok"] is True for target in targets)
    assert automation_connector.collected_provider == "deepseek"
    assert automation_connector.injected_providers == ["chatgpt", "gemini"]

    snapshots_response = client.get("/api/snapshots")
    snapshots = snapshots_response.json()["snapshots"]
    assert any(item["id"] == snapshot["id"] for item in snapshots)


@pytest.mark.parametrize(
    ("source_provider", "target_providers"),
    [
        ("gemini", ["chatgpt", "deepseek"]),
        ("chatgpt", ["gemini", "deepseek"]),
    ],
)
def test_migration_endpoint_supports_primary_bidirectional_flows(tmp_path, source_provider, target_providers):
    automation_connector = FakeAutomationConnector()
    client = _client(tmp_path, automation_connector=automation_connector)

    response = client.post(
        "/api/migrations",
        json={
            "source_provider": source_provider,
            "target_providers": target_providers,
            "question_pack_id": "full_memory",
        },
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["snapshot"]["source_provider"] == source_provider
    assert [target["provider_id"] for target in payload["targets"]] == target_providers
    assert all(target["ok"] is True for target in payload["targets"])
    assert automation_connector.collected_provider == source_provider
    assert automation_connector.injected_providers == target_providers


def test_agent_task_endpoint_returns_trusted_browser_workflow(tmp_path):
    client = _client(tmp_path, automation_connector=FakeAutomationConnector())

    response = client.post(
        "/api/agent/tasks",
        json={
            "source_provider": "gemini",
            "target_providers": ["chatgpt", "deepseek"],
            "question_pack_id": "full_memory",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["mode"] == "agent_assisted"
    assert payload["source_provider"] == "gemini"


def test_onboarding_endpoint_returns_prepare_verify_workflow(tmp_path):
    client = _client(tmp_path, automation_connector=FakeAutomationConnector())

    response = client.post(
        "/api/onboarding/checklist",
        json={
            "source_provider": "chatgpt",
            "target_providers": ["gemini", "deepseek"],
            "endpoint": "http://127.0.0.1:9222",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["source_provider"] == "chatgpt"
    assert payload["target_providers"] == ["gemini", "deepseek"]
    assert payload["migration_command"].startswith("python -m memorycollector.cli migrate-fresh")
    step_ids = [step["id"] for step in payload["steps"]]
    assert "doctor" in step_ids
    assert "cdp_status" in step_ids
    assert "source_login" in step_ids
    assert "target_login_gemini" in step_ids
    assert "verify_pipeline" in step_ids


def test_integrations_endpoint_lists_mcp_ready_connectors(tmp_path):
    client = _client(tmp_path, automation_connector=FakeAutomationConnector())

    response = client.get("/api/integrations")

    assert response.status_code == 200
    payload = response.json()
    connector_ids = [connector["connector_id"] for connector in payload["integrations"]]
    assert "github" in connector_ids
    github = next(connector for connector in payload["integrations"] if connector["connector_id"] == "github")
    assert "mcp_ready" in github["capabilities"]


def test_integration_collect_endpoint_returns_records(tmp_path, monkeypatch):
    client = _client(tmp_path, automation_connector=FakeAutomationConnector())

    class FakeIntegrationConnector:
        def collect(self, *, query=None):
            from memorycollector.integrations import IntegrationRecord

            return [
                IntegrationRecord(
                    source_id="github",
                    record_id="repo",
                    title="Repo summary",
                    text="Recent commit: Add pure memory.",
                    created_at="2026-05-20T00:00:00+00:00",
                    url="https://github.com/example/repo",
                    metadata={"query": query or ""},
                )
            ]

    monkeypatch.setattr("memorycollector.app.DEFAULT_INTEGRATION_REGISTRY.get", lambda connector_id: FakeIntegrationConnector())

    response = client.post("/api/integrations/github/collect", json={"query": "memory"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["connector_id"] == "github"
    assert payload["records"][0]["record_id"] == "repo"
    assert payload["records"][0]["metadata"] == {"query": "memory"}


def test_integration_collect_endpoint_can_save_records(tmp_path, monkeypatch):
    from memorycollector.integration_memory import JsonIntegrationMemoryStore

    integration_store_path = tmp_path / "integration_memory_store.json"
    client = _client(
        tmp_path,
        automation_connector=FakeAutomationConnector(),
        integration_store_path=integration_store_path,
    )

    class FakeIntegrationConnector:
        def collect(self, *, query=None):
            from memorycollector.integrations import IntegrationRecord

            return [
                IntegrationRecord(
                    source_id="gmail",
                    record_id="thread-1",
                    title="Thread summary",
                    text="A durable email decision.",
                    created_at="2026-05-20T00:00:00+00:00",
                    metadata={"query": query or "", "source_type": "mcp", "provenance": "gmail.test"},
                )
            ]

    monkeypatch.setattr("memorycollector.app.DEFAULT_INTEGRATION_REGISTRY.get", lambda connector_id: FakeIntegrationConnector())

    response = client.post("/api/integrations/gmail/collect", json={"query": "memory", "save": True})

    records = JsonIntegrationMemoryStore(integration_store_path).list_records()
    assert response.status_code == 200
    assert response.json()["saved_count"] == 1
    assert records[0].memory_id == "gmail:thread-1"
    assert records[0].provenance == "gmail.test"


def test_integration_collect_endpoint_saves_records_by_default(tmp_path, monkeypatch):
    from memorycollector.integration_memory import JsonIntegrationMemoryStore

    integration_store_path = tmp_path / "integration_memory_store.json"
    client = _client(
        tmp_path,
        automation_connector=FakeAutomationConnector(),
        integration_store_path=integration_store_path,
    )

    class FakeIntegrationConnector:
        def collect(self, *, query=None):
            from memorycollector.integrations import IntegrationRecord

            return [
                IntegrationRecord(
                    source_id="google_calendar",
                    record_id="event-1",
                    title="Deadline",
                    text="Important deadline.",
                    created_at="2026-05-20T00:00:00+00:00",
                    metadata={"query": query or "", "source_type": "google_api", "provenance": "calendar.test"},
                )
            ]

    monkeypatch.setattr("memorycollector.app.DEFAULT_INTEGRATION_REGISTRY.get", lambda connector_id: FakeIntegrationConnector())

    response = client.post("/api/integrations/google_calendar/collect", json={"query": "deadlines"})

    records = JsonIntegrationMemoryStore(integration_store_path).list_records()
    assert response.status_code == 200
    assert response.json()["saved_count"] == 1
    assert records[0].memory_id == "google_calendar:event-1"


def test_memory_library_endpoint_lists_snapshots_and_integration_records(tmp_path):
    from memorycollector.integration_memory import JsonIntegrationMemoryStore
    from memorycollector.integrations import IntegrationRecord

    integration_store_path = tmp_path / "integration_memory_store.json"
    client = _client(tmp_path, integration_store_path=integration_store_path)
    capture_response = client.post(
        "/api/captures",
        json={
            "source_provider": "chatgpt",
            "raw_text": "User prefers local-first memory tools.",
            "tags": ["local"],
        },
    )
    assert capture_response.status_code == 201
    JsonIntegrationMemoryStore(integration_store_path).upsert_records(
        [
            IntegrationRecord(
                source_id="gmail",
                record_id="msg-1",
                title="Email memory",
                text="A recent email mentions a calendar integration.",
                created_at="2999-05-26T10:00:00+00:00",
                metadata={"source_type": "google_api", "provenance": "gmail.messages.get", "tags": ["email"], "updated_at": "2999-05-26T10:05:00+00:00"},
            )
        ],
        collected_at="2999-05-26T10:05:00+00:00",
    )

    response = client.get("/api/memory-library/records")

    assert response.status_code == 200
    records = response.json()["records"]
    assert [record["memory_id"] for record in records] == ["integration:gmail:msg-1", f"snapshot:{capture_response.json()['snapshot']['id']}"]
    assert records[0]["store"] == "integration"
    assert records[0]["source_id"] == "gmail"
    assert records[1]["store"] == "snapshot"
    assert records[1]["tags"] == ["local"]


def test_memory_library_patch_persists_snapshot_record(tmp_path):
    from memorycollector.storage import JsonSnapshotStore

    client = _client(tmp_path)
    capture_response = client.post(
        "/api/captures",
        json={"source_provider": "gemini", "raw_text": "Original full memory.", "tags": ["old"]},
    )
    snapshot_id = capture_response.json()["snapshot"]["id"]

    response = client.patch(
        f"/api/memory-library/records/snapshot:{snapshot_id}",
        json={"title": "Edited memory", "text": "Edited full memory.", "summary": "Edited summary.", "tags": ["edited"]},
    )

    assert response.status_code == 200
    record = response.json()["record"]
    assert record["title"] == "Edited memory"
    assert record["text"] == "Edited full memory."
    stored = JsonSnapshotStore(tmp_path / "memory_store.json").get(snapshot_id)
    assert stored.title == "Edited memory"
    assert stored.raw_text == "Edited full memory."
    assert stored.summary == "Edited summary."
    assert stored.tags == ["edited"]
    assert stored.metadata["updated_by"] == "memory_library"


def test_memory_library_patch_persists_integration_record(tmp_path):
    from memorycollector.integration_memory import JsonIntegrationMemoryStore
    from memorycollector.integrations import IntegrationRecord

    integration_store_path = tmp_path / "integration_memory_store.json"
    store = JsonIntegrationMemoryStore(integration_store_path)
    store.upsert_records(
        [
            IntegrationRecord(
                source_id="google_calendar",
                record_id="event-1",
                title="Original event",
                text="Original event context.",
                created_at="2026-05-26T09:00:00+00:00",
                metadata={"source_type": "google_api"},
            )
        ]
    )
    client = _client(tmp_path, integration_store_path=integration_store_path)

    response = client.patch(
        "/api/memory-library/records/integration:google_calendar:event-1",
        json={"title": "Edited event", "text": "Edited event context.", "tags": ["calendar", "edited"]},
    )

    assert response.status_code == 200
    assert response.json()["record"]["title"] == "Edited event"
    stored = store.get_record("google_calendar:event-1")
    assert stored.title == "Edited event"
    assert stored.text == "Edited event context."
    assert stored.metadata["tags"] == ["calendar", "edited"]
    assert stored.metadata["updated_by"] == "memory_library"


def test_memory_library_delete_removes_snapshot_record(tmp_path):
    from memorycollector.storage import JsonSnapshotStore, SnapshotNotFoundError

    client = _client(tmp_path)
    capture_response = client.post(
        "/api/captures",
        json={"source_provider": "chatgpt", "raw_text": "Delete me.", "tags": ["temp"]},
    )
    snapshot_id = capture_response.json()["snapshot"]["id"]

    response = client.delete(f"/api/memory-library/records/snapshot:{snapshot_id}")

    assert response.status_code == 200
    assert response.json()["deleted"]["memory_id"] == f"snapshot:{snapshot_id}"
    with pytest.raises(SnapshotNotFoundError):
        JsonSnapshotStore(tmp_path / "memory_store.json").get(snapshot_id)


def test_memory_library_delete_removes_integration_record(tmp_path):
    from memorycollector.integration_memory import JsonIntegrationMemoryStore
    from memorycollector.integrations import IntegrationRecord

    integration_store_path = tmp_path / "integration_memory_store.json"
    store = JsonIntegrationMemoryStore(integration_store_path)
    store.upsert_records(
        [
            IntegrationRecord(
                source_id="gmail",
                record_id="msg-1",
                title="Delete email",
                text="Delete this memory.",
                created_at="2026-05-26T09:00:00+00:00",
                metadata={"source_type": "google_api"},
            )
        ]
    )
    client = _client(tmp_path, integration_store_path=integration_store_path)

    response = client.delete("/api/memory-library/records/integration:gmail:msg-1")

    assert response.status_code == 200
    assert response.json()["deleted"]["memory_id"] == "integration:gmail:msg-1"
    with pytest.raises(KeyError):
        store.get_record("gmail:msg-1")


def test_shutdown_route_is_registered_without_exiting_tests(tmp_path):
    client = _client(tmp_path)

    response = client.post("/api/service/shutdown")

    assert response.status_code == 200
    assert response.json()["ok"] is True
