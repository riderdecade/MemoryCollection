import json
from pathlib import Path
import subprocess

from memorycollection.cli import main
from memorycollection.models import MemorySnapshot
from memorycollection.storage import JsonSnapshotStore
from memorycollection.transports import OpenCliTransport, TransportAttempt
from memorycollection.verification import VerificationResult
from memorycollection.web_llm.provider_profiles import get_provider_profile


def _save_snapshot(store_path, snapshot_id: str = "snap-1") -> MemorySnapshot:
    snapshot = MemorySnapshot(
        id=snapshot_id,
        source_provider="deepseek",
        capture_method="web_automation",
        title="DeepSeek automated memory sweep",
        raw_text="User prefers concise technical communication.",
        summary="User prefers concise technical communication.",
        tags=["automation", "deepseek"],
        created_at="2026-05-13T10:30:00+00:00",
        metadata={
            "transfer_package": (
                "# Transfer Package\n\n"
                "## Dialogue-Derived Answers\n\n"
                "### stable_preferences\n\n"
                "Prefers concise technical communication.\n"
            ),
            "normalized_memory": {
                "stable_preferences": ["Prefers concise technical communication."],
            }
        },
    )
    JsonSnapshotStore(store_path).save(snapshot)
    return snapshot


def _completed_responses(questions: list, answer_prefix: str = "Complete memory answer") -> list:
    return [
        type("Resp", (), {
            "question_id": question.id,
            "question_text": question.text,
            "answer_text": f"{answer_prefix}: {question.id}",
            "status": "completed",
            "error": None,
        })()
        for question in questions
    ]


def test_cli_snapshots_lists_timestamped_store_entries(tmp_path, capsys):
    store_path = tmp_path / "memory_store.json"
    snapshot = _save_snapshot(store_path)
    snapshot.metadata["raw_file"] = "runtime/agent_runs/deepseek_memory.md"
    JsonSnapshotStore(store_path).save(snapshot)

    exit_code = main(["snapshots", "--store", str(store_path)])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "created_at" in captured.out
    assert "source_provider" in captured.out
    assert "2026-05-13T10:30:00+00:00" in captured.out
    assert "deepseek" in captured.out
    assert "snap-1" in captured.out
    assert "runtime/agent_runs/deepseek_memory.md" in captured.out


def test_cli_providers_lists_deepseek_and_chatgpt(capsys):
    exit_code = main(["providers"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "deepseek" in captured.out
    assert "chatgpt" in captured.out


def test_provider_profiles_configure_only_chatgpt_source_settings_extraction():
    chatgpt_settings = get_provider_profile("chatgpt").source_settings_extraction
    assert chatgpt_settings is not None
    assert chatgpt_settings.transport == "cdp"
    for provider_id in ("gemini", "kimi", "doubao", "deepseek", "grok"):
        assert get_provider_profile(provider_id).source_settings_extraction is None


def test_cli_question_packs_lists_deepseek_pack(capsys):
    exit_code = main(["question-packs"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "deepseek" in captured.out
    assert "full_memory" in captured.out


def test_cli_integrations_lists_github_connector(capsys):
    exit_code = main(["integrations"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "github" in captured.out
    assert "mcp_ready" in captured.out


def test_cli_capabilities_outputs_agent_discovery_json(capsys):
    exit_code = main(["capabilities", "--json"])

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    groups = {capability["id"]: capability for capability in payload["capabilities"]}
    assert exit_code == 0
    assert "web_llm_migration" in groups
    assert "external_app_memory" in groups
    assert "local_memory_library" in groups
    assert "environment" in groups
    assert "agent_surface" in groups
    assert "migrate-fresh" in groups["web_llm_migration"]["commands"]
    assert "collect-integration" in groups["external_app_memory"]["commands"]
    agent_products = {product["id"]: product for product in payload["agent_products"]}
    assert {"codex", "cursor", "claude_code", "github_copilot", "hermes", "openclaw", "workbuddy", "domestic_workspace_agent"}.issubset(agent_products)
    assert agent_products["hermes"]["status"] == "adapter_ready"
    assert agent_products["openclaw"]["status"] == "adapter_ready"
    assert agent_products["workbuddy"]["family"] == "domestic_workspace_agent"
    assert agent_products["domestic_workspace_agent"]["mounting_mode"] == "repo_cli_workspace"
    assert "bootstrap_steps" in agent_products["workbuddy"]
    assert "workflow_hints" in agent_products["domestic_workspace_agent"]


def test_cli_capabilities_outputs_readable_summary(capsys):
    exit_code = main(["capabilities"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "agent-mounted" in captured.out
    assert "web_llm_migration" in captured.out
    assert "python -m memorycollection.cli migrate-fresh" in captured.out


def test_cli_collect_integration_outputs_record_metadata(tmp_path, capsys, monkeypatch):
    from memorycollection.integrations import IntegrationRecord

    monkeypatch.setattr("memorycollection.cli.DEFAULT_INTEGRATION_STORE_PATH", tmp_path / "integration_memory_store.json")

    class FakeConnector:
        def collect(self, *, query=None):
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

    monkeypatch.setattr("memorycollection.cli.DEFAULT_INTEGRATION_REGISTRY.get", lambda connector_id: FakeConnector())

    exit_code = main(["collect-integration", "--connector", "github", "--query", "memory"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "connector_id=github" in captured.out
    assert "record_id=repo" in captured.out
    assert "title=Repo summary" in captured.out
    assert "saved_count=1" in captured.out


def test_cli_collect_integration_can_save_to_local_integration_memory_store(tmp_path, capsys, monkeypatch):
    from memorycollection.integration_memory import JsonIntegrationMemoryStore
    from memorycollection.integrations import IntegrationRecord

    store_path = tmp_path / "integration_memory_store.json"

    class FakeConnector:
        def collect(self, *, query=None):
            return [
                IntegrationRecord(
                    source_id="github",
                    record_id="repo",
                    title="Repo summary",
                    text="Recent commit: Add pure memory.",
                    created_at="2026-05-20T00:00:00+00:00",
                    url="https://github.com/example/repo",
                    metadata={"query": query or "", "source_type": "github_mcp", "provenance": "github.test"},
                )
            ]

    monkeypatch.setattr("memorycollection.cli.DEFAULT_INTEGRATION_REGISTRY.get", lambda connector_id: FakeConnector())

    exit_code = main(
        [
            "collect-integration",
            "--connector",
            "github",
            "--query",
            "memory",
            "--save",
            "--integration-store",
            str(store_path),
        ]
    )

    captured = capsys.readouterr()
    records = JsonIntegrationMemoryStore(store_path).list_records()
    assert exit_code == 0
    assert "saved_count=1" in captured.out
    assert records[0].memory_id == "github:repo"
    assert records[0].source_type == "github_mcp"


def test_cli_collect_integration_saves_by_default(tmp_path, capsys, monkeypatch):
    from memorycollection.integration_memory import JsonIntegrationMemoryStore
    from memorycollection.integrations import IntegrationRecord

    store_path = tmp_path / "integration_memory_store.json"
    monkeypatch.setattr("memorycollection.cli.DEFAULT_INTEGRATION_STORE_PATH", store_path)

    class FakeConnector:
        def collect(self, *, query=None):
            return [
                IntegrationRecord(
                    source_id="gmail",
                    record_id="thread-1",
                    title="Thread summary",
                    text="Decision preserved.",
                    created_at="2026-05-20T00:00:00+00:00",
                    metadata={"query": query or "", "source_type": "google_api", "provenance": "gmail.test"},
                )
            ]

    monkeypatch.setattr("memorycollection.cli.DEFAULT_INTEGRATION_REGISTRY.get", lambda connector_id: FakeConnector())

    exit_code = main(["collect-integration", "--connector", "gmail", "--query", "memory"])

    captured = capsys.readouterr()
    records = JsonIntegrationMemoryStore(store_path).list_records()
    assert exit_code == 0
    assert "saved_count=1" in captured.out
    assert records[0].memory_id == "gmail:thread-1"


def test_cli_probe_integration_outputs_probe_summary(capsys, monkeypatch):
    from memorycollection.integrations.diagnostics import IntegrationProbeResult

    monkeypatch.setattr(
        "memorycollection.cli.probe_integration_connector",
        lambda connector_id, timeout_seconds=30.0: IntegrationProbeResult(
            connector_id=connector_id,
            configured=True,
            server_reachable=True,
            compatible=False,
            status="tool_mismatch",
            detail="MCP server is reachable but tool names do not match.",
            command_env="MEMORYCOLLECTION_MCP_GITHUB_COMMAND",
            legacy_command_env="MEMORYCOLLECTION_GITHUB_MCP_COMMAND",
            command_preview="npx --yes @modelcontextprotocol/server-github",
            expected_tools=("github.get_profile",),
            available_tools=("search_repositories",),
            matched_tools=(),
            missing_tools=("github.get_profile",),
        ),
    )

    exit_code = main(["probe-integration", "--connector", "github"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "connector_id=github" in captured.out
    assert "status=tool_mismatch" in captured.out
    assert "compatible=false" in captured.out
    assert "missing_tools=github.get_profile" in captured.out


def test_cli_probe_integration_outputs_github_auth_summary(capsys, monkeypatch):
    from memorycollection.integrations.diagnostics import IntegrationProbeResult

    monkeypatch.setattr(
        "memorycollection.cli.probe_integration_connector",
        lambda connector_id, timeout_seconds=30.0: IntegrationProbeResult(
            connector_id=connector_id,
            configured=True,
            server_reachable=True,
            compatible=True,
            status="compatible",
            detail="MCP server is reachable and expected tools are available.",
            command_env="MEMORYCOLLECTION_MCP_GITHUB_COMMAND",
            legacy_command_env="MEMORYCOLLECTION_GITHUB_MCP_COMMAND",
            command_preview="npx --yes @modelcontextprotocol/server-github",
            expected_tools=("search_users",),
            available_tools=("search_users",),
            matched_tools=("search_users",),
            missing_tools=(),
            auth_status="authenticated",
            auth_detail="Authenticated as riderdecade.",
            auth_account_login="riderdecade",
            auth_account_name="Tao Qiang",
            auth_account_url="https://github.com/riderdecade",
            auth_scopes=("repo", "read:user"),
            auth_token_env="GITHUB_PERSONAL_ACCESS_TOKEN",
        ),
    )

    exit_code = main(["probe-integration", "--connector", "github"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "auth_status=authenticated" in captured.out
    assert "auth_account_login=riderdecade" in captured.out
    assert "auth_account_name=Tao Qiang" in captured.out
    assert "auth_scopes=repo,read:user" in captured.out
    assert "auth_token_env=GITHUB_PERSONAL_ACCESS_TOKEN" in captured.out


def test_cli_probe_integration_forwards_timeout_seconds(capsys, monkeypatch):
    from memorycollection.integrations.diagnostics import IntegrationProbeResult

    captured_args = {}

    def fake_probe(connector_id, timeout_seconds=30.0):
        captured_args["connector_id"] = connector_id
        captured_args["timeout_seconds"] = timeout_seconds
        return IntegrationProbeResult(
            connector_id=connector_id,
            configured=False,
            server_reachable=False,
            compatible=False,
            status="not_configured",
            detail="No connector configured.",
            command_env="MEMORYCOLLECTION_MCP_GITHUB_COMMAND",
            legacy_command_env="MEMORYCOLLECTION_GITHUB_MCP_COMMAND",
        )

    monkeypatch.setattr("memorycollection.cli.probe_integration_connector", fake_probe)

    exit_code = main(["probe-integration", "--connector", "github", "--timeout-seconds", "1.5"])

    assert exit_code == 0
    assert captured_args == {"connector_id": "github", "timeout_seconds": 1.5}


def test_cli_build_prompt_prints_continuity_message(tmp_path, capsys):
    store_path = tmp_path / "memory_store.json"
    _save_snapshot(store_path)

    exit_code = main(
        [
            "build-prompt",
            "--store",
            str(store_path),
            "--snapshot-id",
            "snap-1",
            "--target-provider",
            "chatgpt",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Target provider: ChatGPT" in captured.out
    assert "Derived transfer package:" in captured.out
    assert "Prefers concise technical communication." in captured.out


def test_cli_build_prompt_can_write_utf8_output_file(tmp_path, capsys):
    store_path = tmp_path / "memory_store.json"
    output_file = tmp_path / "handoff.txt"
    snapshot = _save_snapshot(store_path)

    exit_code = main(
        [
            "build-prompt",
            "--store",
            str(store_path),
            "--snapshot-id",
            snapshot.id,
            "--target-provider",
            "chatgpt",
            "--output-file",
            str(output_file),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "prompt_file=" in captured.out
    assert output_file.read_text(encoding="utf-8").startswith(
        "You are continuing work with me using a memory package"
    )
    metadata = json.loads(output_file.with_suffix(output_file.suffix + ".meta.json").read_text(encoding="utf-8"))
    assert metadata["snapshot_ids"] == [snapshot.id]
    assert metadata["snapshot_created_at"] == {snapshot.id: snapshot.created_at}
    assert metadata["target_provider"] == "chatgpt"
    assert metadata["store_path"] == str(store_path.resolve())


def test_cli_doctor_treats_opencli_as_optional(tmp_path, capsys, monkeypatch):
    def fake_environment(*, chrome_path):
        return [
            VerificationResult("python", True, "python=3.13.5"),
            VerificationResult("opencli", False, "opencli not found in PATH", required=False),
            VerificationResult("chrome", True, str(chrome_path)),
        ]

    monkeypatch.setattr("memorycollection.cli.verify_environment", fake_environment)
    monkeypatch.setattr(
        "memorycollection.cli.verify_runtime_paths",
        lambda *, store_path, raw_dir: [VerificationResult("runtime_paths", True, "paths writable")],
    )

    exit_code = main(
        [
            "doctor",
            "--store",
            str(tmp_path / "data" / "memory_store.json"),
            "--raw-dir",
            str(tmp_path / "runtime" / "agent_runs"),
            "--chrome-path",
            str(tmp_path / "chrome.exe"),
            "--skip-cdp",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "opencli\tok=false\trequired=false" in captured.out


def test_cli_find_browser_prints_detected_browser(capsys, monkeypatch):
    class FakeBrowser:
        name = "Microsoft Edge"
        path = r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"
        profile_dir = r"%LOCALAPPDATA%\Microsoft\Edge\User Data"

    monkeypatch.setattr("memorycollection.cli.find_browser", lambda: FakeBrowser())

    exit_code = main(["find-browser"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "name=Microsoft Edge" in captured.out
    assert "path=C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe" in captured.out
    assert "profile=%LOCALAPPDATA%\\Microsoft\\Edge\\User Data" in captured.out


def test_cli_find_browser_lists_all_detected_browsers(capsys, monkeypatch):
    class FakeBrowser:
        def __init__(self, name: str, path: str, profile_dir: str):
            self.name = name
            self.path = path
            self.profile_dir = profile_dir

    monkeypatch.setattr(
        "memorycollection.cli.list_available_browsers",
        lambda: [
            FakeBrowser("Google Chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "~/Library/Application Support/Google/Chrome"),
            FakeBrowser("Arc", "/Applications/Arc.app/Contents/MacOS/Arc", "~/Library/Application Support/Arc/User Data"),
        ],
    )

    exit_code = main(["find-browser", "--list-all"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "name=Google Chrome\tpath=/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" in captured.out
    assert "name=Arc\tpath=/Applications/Arc.app/Contents/MacOS/Arc" in captured.out


def test_cli_check_logins_reports_each_provider_and_nonzero_for_missing_tab(capsys, monkeypatch):
    monkeypatch.setattr(
        "memorycollection.cli.check_provider_logins",
        lambda endpoint, providers, settle_seconds, max_wait_seconds, poll_interval_seconds: {
            "chatgpt": "likely_logged_in",
            "gemini": "no_tab",
        },
    )

    exit_code = main(
        [
            "check-logins",
            "--provider",
            "chatgpt",
            "--provider",
            "gemini",
            "--settle-seconds",
            "0",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "chatgpt\tlikely_logged_in" in captured.out
    assert "gemini\tno_tab" in captured.out


def test_cli_memory_records_lists_traceable_snapshots(tmp_path, capsys):
    store_path = tmp_path / "memory_store.json"
    snapshot = _save_snapshot(store_path, snapshot_id="traceable")
    snapshot.metadata.update(
        {
            "migration_run_id": "run-1",
            "transport": "cdp",
            "pipeline_log": "runtime/agent_runs/migration.jsonl",
        }
    )
    JsonSnapshotStore(store_path).save(snapshot)

    exit_code = main(["memory-records", "--store", str(store_path)])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "snapshot_id" in captured.out
    assert "traceable" in captured.out
    assert "run-1" in captured.out
    assert "runtime/agent_runs/migration.jsonl" in captured.out


def test_cli_memory_records_auto_detects_integration_store(tmp_path, capsys):
    from memorycollection.integration_memory import IntegrationMemoryRecord, JsonIntegrationMemoryStore

    store_path = tmp_path / "integration_memory_store.json"
    JsonIntegrationMemoryStore(store_path).save_record(
        IntegrationMemoryRecord(
            memory_id="github:github:memory:abc123",
            source_id="github",
            record_id="github:memory:abc123",
            title="RIS-assisted Charging GitHub memory",
            text="Repository memory summary.",
            created_at="2026-06-02T00:00:00+00:00",
            updated_at="2026-06-02T00:01:00+00:00",
            collected_at="2026-06-02T00:02:00+00:00",
            url="https://github.com/riderdecade/RIS-assisted-Charging",
            source_type="github_consolidated_memory",
            provenance="github_mcp",
        )
    )

    exit_code = main(["memory-records", "--store", str(store_path)])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "memory_id" in captured.out
    assert "source_id" in captured.out
    assert "github:github:memory:abc123" in captured.out
    assert "RIS-assisted Charging GitHub memory" in captured.out


def test_opencli_new_chat_uses_provider_profile_names():
    commands: list[list[str]] = []

    def fake_runner(command, **kwargs):
        commands.append(command)
        returncode = 0 if command[-2:] == ["--name", "New Chat"] else 1
        return subprocess.CompletedProcess(command, returncode, stdout="", stderr="")

    transport = OpenCliTransport(binary_finder=lambda binary: "opencli", command_runner=fake_runner)

    transport._open_new_chat_if_available("gemini-browser-collect", "gemini")

    assert "button[aria-label='New Chat']" in get_provider_profile("gemini").new_chat_selectors
    assert any(command[-2:] == ["--name", "New Chat"] for command in commands)


def test_cli_verify_pipeline_reports_artifact_and_freshness_status(tmp_path, capsys):
    store_path = tmp_path / "memory_store.json"
    snapshot = _save_snapshot(store_path)
    memory_file = tmp_path / "memory.md"
    memory_file.write_text(
        "# Exact Extracted Answers\n\n### Exact Model Answer\n\nActual assistant reply.\n",
        encoding="utf-8",
    )
    transfer_file = tmp_path / "transfer.md"
    transfer_file.write_text(
        "# Transfer Package\n\n## Dialogue-Derived Answers\n\n### stable_preferences\n\nActual assistant reply.\n",
        encoding="utf-8",
    )
    snapshot.metadata["memory_file"] = str(memory_file)
    snapshot.metadata["transfer_package_file"] = str(transfer_file)
    JsonSnapshotStore(store_path).save(snapshot)

    exit_code = main(
        [
            "verify-pipeline",
            "--store",
            str(store_path),
            "--snapshot-id",
            snapshot.id,
            "--chrome-path",
            str(tmp_path / "missing_chrome.exe"),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "exact_answers_structure\tok=true" in captured.out
    assert "transfer_package_structure\tok=true" in captured.out
    assert "snapshot_freshness\tok=true" in captured.out


def test_cli_verify_pipeline_validates_prompt_metadata_when_requested(tmp_path, capsys):
    store_path = tmp_path / "memory_store.json"
    snapshot = _save_snapshot(store_path)
    memory_file = tmp_path / "memory.md"
    memory_file.write_text(
        "# Exact Extracted Answers\n\n### Exact Model Answer\n\nActual assistant reply.\n",
        encoding="utf-8",
    )
    transfer_file = tmp_path / "transfer.md"
    transfer_file.write_text(
        "# Transfer Package\n\n## Dialogue-Derived Answers\n\n### stable_preferences\n\nActual assistant reply.\n",
        encoding="utf-8",
    )
    prompt_file = tmp_path / "handoff.txt"
    prompt_file.write_text("prompt body", encoding="utf-8")
    prompt_file.with_suffix(".txt.meta.json").write_text(
        json.dumps(
            {
                "snapshot_ids": [snapshot.id],
                "snapshot_created_at": {snapshot.id: snapshot.created_at},
                "source_providers": {snapshot.id: snapshot.source_provider},
                "target_provider": "chatgpt",
                "prompt_file": str(prompt_file),
                "prompt_file_created_at": "2026-05-13T10:31:00+00:00",
            }
        ),
        encoding="utf-8",
    )
    snapshot.metadata["memory_file"] = str(memory_file)
    snapshot.metadata["transfer_package_file"] = str(transfer_file)
    JsonSnapshotStore(store_path).save(snapshot)

    exit_code = main(
        [
            "verify-pipeline",
            "--store",
            str(store_path),
            "--snapshot-id",
            snapshot.id,
            "--target-provider",
            "chatgpt",
            "--prompt-file",
            str(prompt_file),
            "--chrome-path",
            str(tmp_path / "missing_chrome.exe"),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "prompt_metadata\tok=false" in captured.out
    assert "store_path" in captured.out


def test_cli_cdp_status_uses_cdp_connector(capsys, monkeypatch):
    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def status(self) -> dict:
            return {
                "ok": True,
                "endpoint": self.endpoint,
                "browser": "Chrome/1",
                "pages": [{"title": "ChatGPT", "url": "https://chatgpt.com/"}],
            }

    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(["cdp-status", "--endpoint", "http://127.0.0.1:9222"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "endpoint=http://127.0.0.1:9222" in captured.out
    assert "page\tChatGPT\thttps://chatgpt.com/" in captured.out


def test_cli_cdp_open_uses_cdp_connector(capsys, monkeypatch):
    opened: dict[str, str] = {}

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str):
            opened["endpoint"] = endpoint

        def open_provider(self, provider_id: str) -> dict:
            opened["provider_id"] = provider_id
            return {"ok": True, "provider_id": provider_id, "url": "https://gemini.google.com/app"}

    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(["cdp-open", "--provider", "gemini"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert opened == {"endpoint": "http://127.0.0.1:9222", "provider_id": "gemini"}
    assert "url=https://gemini.google.com/app" in captured.out


def test_cli_cdp_settings_extract_writes_entries_without_full_migration(tmp_path, capsys, monkeypatch):
    output_file = tmp_path / "chatgpt_settings_memory.md"
    called: dict[str, str] = {}

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str):
            called["endpoint"] = endpoint

        def extract_saved_memories_from_settings(self, provider_id: str) -> dict:
            called["provider_id"] = provider_id
            return {
                "ok": True,
                "provider_id": provider_id,
                "entries": [
                    "The user prefers direct, operational answers.",
                    "The user works on MemoryCollection migration tooling.",
                ],
                "checked_entries": ["Personalization", "Manage memories", "Memory summary"],
                "source": "chatgpt_personalization_manage_memory",
                "url": "https://chatgpt.com/",
                "message": "Extracted 2 saved memories from ChatGPT settings via CDP.",
            }

    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "cdp-settings-extract",
            "--provider",
            "chatgpt",
            "--output-file",
            str(output_file),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert called == {"endpoint": "http://127.0.0.1:9222", "provider_id": "chatgpt"}
    assert "settings_source=chatgpt\tok=true\tentries=2" in captured.out
    assert "settings_file=" in captured.out
    saved = output_file.read_text(encoding="utf-8")
    assert "## ChatGPT Settings Memory" in saved
    assert "The user prefers direct, operational answers." in saved


def test_cli_cdp_settings_import_uses_direct_text(capsys, monkeypatch):
    imported: dict[str, str] = {}

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str):
            imported["endpoint"] = endpoint

        def import_settings_memory(self, provider_id: str, import_text: str) -> dict:
            imported["provider_id"] = provider_id
            imported["text"] = import_text
            return {
                "ok": True,
                "provider_id": provider_id,
                "import_chars": len(import_text),
                "submitted_verified": True,
                "url": "https://chatgpt.com/",
                "message": "Imported memory through ChatGPT memory summary via CDP.",
            }

    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "cdp-settings-import",
            "--provider",
            "chatgpt",
            "--text",
            "The user wants setting memory extraction to be fast.",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert imported["endpoint"] == "http://127.0.0.1:9222"
    assert imported["provider_id"] == "chatgpt"
    assert imported["text"] == "The user wants setting memory extraction to be fast."
    assert "settings_target=chatgpt\tok=true\timport_chars=52" in captured.out
    assert "submitted_verified=true" in captured.out


def test_cli_cdp_inject_uses_built_prompt_and_cdp_connector(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    _save_snapshot(store_path)
    injected: dict[str, str] = {}

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str):
            injected["endpoint"] = endpoint

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            injected["provider_id"] = provider_id
            injected["prompt"] = prompt
            return {"ok": True, "provider_id": provider_id, "url": "https://chatgpt.com/c/test"}

    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "cdp-inject",
            "--store",
            str(store_path),
            "--snapshot-id",
            "snap-1",
            "--target-provider",
            "chatgpt",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert injected["endpoint"] == "http://127.0.0.1:9222"
    assert injected["provider_id"] == "chatgpt"
    assert "Target provider: ChatGPT" in injected["prompt"]
    assert "url=https://chatgpt.com/c/test" in captured.out


def test_cli_cdp_inject_rejects_prompt_file_with_mismatched_metadata(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    _save_snapshot(store_path, snapshot_id="fresh-snap")
    prompt_file = tmp_path / "transfer_gemini.txt"
    prompt_file.write_text("stale prompt", encoding="utf-8")
    prompt_file.with_suffix(prompt_file.suffix + ".meta.json").write_text(
        json.dumps(
            {
                "snapshot_ids": ["old-snap"],
                "snapshot_created_at": {"old-snap": "2026-05-13T09:00:00+00:00"},
                "target_provider": "gemini",
                "prompt_file": str(prompt_file),
                "prompt_file_created_at": "2026-05-13T09:05:00+00:00",
            }
        ),
        encoding="utf-8",
    )
    injected = {"called": False}

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            injected["called"] = True
            return {"ok": True, "provider_id": provider_id, "url": "https://gemini.google.com/app/test"}

    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "cdp-inject",
            "--store",
            str(store_path),
            "--snapshot-id",
            "fresh-snap",
            "--target-provider",
            "gemini",
            "--prompt-file",
            str(prompt_file),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert injected["called"] is False
    assert "Prompt metadata does not match requested snapshot ids" in captured.err


def test_cli_cdp_inject_rejects_prompt_file_when_newer_snapshot_exists(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    older = _save_snapshot(store_path, snapshot_id="snap-old")
    newer = older.model_copy(update={"id": "snap-new", "created_at": "2026-05-13T10:35:00+00:00"})
    JsonSnapshotStore(store_path).save(newer)
    prompt_file = tmp_path / "transfer_gemini.txt"
    prompt_file.write_text("fresh enough prompt", encoding="utf-8")
    prompt_file.with_suffix(prompt_file.suffix + ".meta.json").write_text(
        json.dumps(
            {
                "snapshot_ids": ["snap-old"],
                "snapshot_created_at": {"snap-old": older.created_at},
                "source_providers": {"snap-old": older.source_provider},
                "target_provider": "gemini",
                "prompt_file": str(prompt_file),
                "prompt_file_created_at": "2026-05-13T10:31:00+00:00",
                "store_path": str(store_path.resolve()),
            }
        ),
        encoding="utf-8",
    )
    injected = {"called": False}

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            injected["called"] = True
            return {"ok": True, "provider_id": provider_id, "url": "https://gemini.google.com/app/test"}

    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "cdp-inject",
            "--store",
            str(store_path),
            "--snapshot-id",
            "snap-old",
            "--target-provider",
            "gemini",
            "--prompt-file",
            str(prompt_file),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert injected["called"] is False
    assert "Newer snapshot exists for source provider deepseek" in captured.err


def test_cli_cdp_collect_saves_agent_memory_from_cdp(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    raw_file = tmp_path / "gemini_memory.md"

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            return _completed_responses(questions, "User prefers direct, factual engineering communication")

    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "cdp-collect",
            "--store",
            str(store_path),
            "--provider",
            "gemini",
            "--raw-file",
            str(raw_file),
        ]
    )

    captured = capsys.readouterr()
    snapshots = JsonSnapshotStore(store_path).list()
    assert exit_code == 0
    assert raw_file.read_text(encoding="utf-8").startswith("# Gemini Memory Capture")
    assert len(snapshots) == 1
    assert snapshots[0].source_provider == "gemini"
    assert "snapshot_id=" in captured.out


def test_cli_cdp_collect_rejects_incomplete_question_pack(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    raw_file = tmp_path / "chatgpt_memory.md"
    failed_question_id = ""

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            nonlocal failed_question_id
            first_question, second_question = questions[0], questions[1]
            failed_question_id = second_question.id
            return [
                type("Resp", (), {
                    "question_id": first_question.id,
                    "question_text": first_question.text,
                    "answer_text": "User prefers direct, factual engineering communication.",
                    "status": "completed",
                    "error": None,
                })(),
                type("Resp", (), {
                    "question_id": second_question.id,
                    "question_text": second_question.text,
                    "answer_text": "",
                    "status": "failed",
                    "error": "model was still responding",
                })(),
            ]

    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "cdp-collect",
            "--store",
            str(store_path),
            "--provider",
            "chatgpt",
            "--raw-file",
            str(raw_file),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert raw_file.exists()
    assert JsonSnapshotStore(store_path).list() == []
    assert "snapshot_id=" not in captured.out
    assert "Memory extraction incomplete" in captured.err
    assert failed_question_id in captured.err


def test_cli_cdp_collect_rejects_completed_no_response_placeholders(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    raw_file = tmp_path / "gemini_raw.md"

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            return [
                type(
                    "Resp",
                    (),
                    {
                        "question_id": question.id,
                        "question_text": question.text,
                        "answer_text": "💬 [NO RESPONSE] No Gemini response within 60s.",
                        "status": "completed",
                        "error": None,
                    },
                )()
                for question in questions
            ]

    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "cdp-collect",
            "--store",
            str(store_path),
            "--provider",
            "gemini",
            "--raw-file",
            str(raw_file),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert raw_file.exists()
    assert JsonSnapshotStore(store_path).list() == []
    assert "snapshot_id=" not in captured.out
    assert "Memory extraction incomplete" in captured.err
    assert "low_quality=" in captured.err


def test_cli_agent_task_prints_trusted_browser_instructions(capsys):
    exit_code = main(
        [
            "agent-task",
            "--source-provider",
            "gemini",
            "--target-provider",
            "chatgpt",
            "--target-provider",
            "deepseek",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "cdp-status" in captured.out
    assert "cdp-collect" in captured.out
    assert "cdp-inject" in captured.out
    assert "USER_ACTION_REQUIRED" in captured.out
    assert "already-opened, trusted browser" in captured.out
    assert "Do not launch MemoryCollection's Playwright browser" in captured.out
    assert "python -m memorycollection.cli save-capture" in captured.out
    assert "python -m memorycollection.cli build-prompt" in captured.out
    assert "complete extraction" in captured.out
    assert "python -m memorycollection.cli snapshots" in captured.out
    assert "prompt metadata" in captured.out
    assert "CDP-first" in captured.out
    assert "pipeline_log" in captured.out
    assert "migrate-fresh" in captured.out
    assert "save durable memory" in captured.out


def test_cli_save_capture_stores_agent_collected_memory(tmp_path, capsys):
    store_path = tmp_path / "memory_store.json"
    raw_file = tmp_path / "chatgpt-memory.md"
    raw_file.write_text("## Question 1\nThe user wants skill-first memory migration.", encoding="utf-8")

    exit_code = main(
        [
            "save-capture",
            "--store",
            str(store_path),
            "--source-provider",
            "chatgpt",
            "--raw-file",
            str(raw_file),
            "--tag",
            "agent-assisted",
            "--tag",
            "trusted-browser",
        ]
    )

    captured = capsys.readouterr()
    snapshots = JsonSnapshotStore(store_path).list()
    assert exit_code == 0
    assert len(snapshots) == 1
    assert snapshots[0].source_provider == "chatgpt"
    assert snapshots[0].capture_method == "manual_paste"
    assert snapshots[0].raw_text == "## Question 1\nThe user wants skill-first memory migration."
    assert snapshots[0].tags == ["agent-assisted", "trusted-browser"]
    assert snapshots[0].metadata["raw_file"] == str(raw_file)
    assert "snapshot_id=" in captured.out


def test_cli_migrate_fresh_collects_current_snapshot_and_injects_targets(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    raw_dir = tmp_path / "agent_runs"
    calls = {"collected": None, "injected": []}

    class FakeOpenCliTransport:
        def probe(self):
            return TransportAttempt(name="opencli", ok=False, reason="no provider command")

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            return {"ok": False, "provider_id": provider_id, "url": "", "message": "opencli unavailable"}

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def status(self) -> dict:
            return {"ok": True, "endpoint": self.endpoint, "browser": "Chrome/1", "pages": []}

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            calls["collected"] = provider_id
            return _completed_responses(questions, "Fresh migration memory answer")

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            calls["injected"].append((provider_id, prompt))
            return {"ok": True, "provider_id": provider_id, "url": f"https://{provider_id}.test/new-chat"}

    monkeypatch.setattr("memorycollection.cli.OpenCliTransport", FakeOpenCliTransport)
    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "migrate-fresh",
            "--store",
            str(store_path),
            "--source-provider",
            "gemini",
            "--target-provider",
            "chatgpt",
            "--target-provider",
            "deepseek",
            "--raw-dir",
            str(raw_dir),
            "--prefer-opencli",
        ]
    )

    captured = capsys.readouterr()
    snapshots = JsonSnapshotStore(store_path).list()
    assert exit_code == 0
    assert calls["collected"] == "gemini"
    assert [provider_id for provider_id, _ in calls["injected"]] == ["chatgpt", "deepseek"]
    assert len(snapshots) == 1
    snapshot = snapshots[0]
    assert snapshot.source_provider == "gemini"
    assert snapshot.metadata["migration_run_id"]
    assert snapshot.metadata["transport"] == "cdp"
    assert snapshot.metadata["question_pack_version"] == "2026-05-18.memory-extraction-v5"
    assert snapshot.metadata["transport_attempts"][0]["name"] == "opencli"
    assert snapshot.metadata["transport_attempts"][0]["ok"] is False
    raw_file = raw_dir / snapshot.metadata["raw_file"].split("/")[-1]
    memory_file = raw_dir / snapshot.metadata["memory_file"].split("/")[-1]
    transfer_package_file = raw_dir / snapshot.metadata["transfer_package_file"].split("/")[-1]
    derived_memory_file = raw_dir / snapshot.metadata["derived_memory_file"].split("/")[-1]
    assert raw_file.exists()
    assert memory_file.exists()
    assert transfer_package_file.exists()
    assert derived_memory_file.exists()
    raw_text = raw_file.read_text(encoding="utf-8")
    memory_text = memory_file.read_text(encoding="utf-8")
    transfer_package_text = transfer_package_file.read_text(encoding="utf-8")
    derived_memory_text = derived_memory_file.read_text(encoding="utf-8")
    assert "Migration run id:" in raw_text
    assert "Fresh migration memory answer" in raw_text
    assert memory_text.startswith("# Exact Extracted Answers")
    assert "### Exact Model Answer" in memory_text
    assert transfer_package_text.startswith("# Transfer Package")
    assert derived_memory_text.startswith("# Derived Memory Package")
    assert "Collected at:" in memory_text
    assert "璇" not in raw_text
    assert "migration_run_id=" in captured.out
    assert "snapshot_id=" in captured.out
    assert "raw_file=" in captured.out
    assert "memory_file=" in captured.out
    assert "transfer_package_file=" in captured.out
    assert "prompt_file=" in captured.out
    assert "prompt_metadata_file=" in captured.out
    assert "target=chatgpt\tok=true" in captured.out


def test_cli_migrate_fresh_persists_retry_metadata_from_collection_report(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    raw_dir = tmp_path / "agent_runs"

    class FakeOpenCliTransport:
        def probe(self):
            return TransportAttempt(name="opencli", ok=False, reason="unsupported")

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            return {"ok": False, "provider_id": provider_id, "url": "", "message": "opencli unavailable"}

        def extract_saved_memories_from_settings(self, provider_id: str) -> dict:
            return {
                "ok": True,
                "provider_id": provider_id,
                "entries": [],
                "checked_entries": ["Manage memories"],
                "message": "No settings memories found.",
            }

    class FakeCollectionReport:
        def __init__(self):
            self.rounds_attempted = 2
            self.retry_question_ids = ["stable_preferences"]
            self.attempt_count_by_question = {"identity_profile": 1, "stable_preferences": 2}
            self.final_answer_round_by_question = {"identity_profile": 1, "stable_preferences": 2}

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback
            self.last_collection_report = None

        def status(self) -> dict:
            return {"ok": True, "endpoint": self.endpoint, "browser": "Chrome/1", "pages": []}

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            self.last_collection_report = FakeCollectionReport()
            return _completed_responses(questions, "Fresh migration answer with enough detail to pass validation")

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            return {"ok": True, "provider_id": provider_id, "url": f"https://{provider_id}.test/new-chat"}

    monkeypatch.setattr("memorycollection.cli.OpenCliTransport", FakeOpenCliTransport)
    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "migrate-fresh",
            "--store",
            str(store_path),
            "--source-provider",
            "chatgpt",
            "--target-provider",
            "chatgpt",
            "--raw-dir",
            str(raw_dir),
            "--prefer-opencli",
        ]
    )

    captured = capsys.readouterr()
    snapshot = JsonSnapshotStore(store_path).list()[0]
    raw_file = raw_dir / snapshot.metadata["raw_file"].split("/")[-1]
    raw_text = raw_file.read_text(encoding="utf-8")

    assert exit_code == 0
    assert snapshot.metadata["extraction_rounds"] == 2
    assert snapshot.metadata["retry_question_ids"] == ["stable_preferences"]
    assert snapshot.metadata["attempt_count_by_question"] == {
        "identity_profile": 1,
        "stable_preferences": 2,
    }
    assert snapshot.metadata["final_answer_round_by_question"] == {
        "identity_profile": 1,
        "stable_preferences": 2,
    }
    assert "Extraction rounds attempted: 2" in raw_text
    assert "Retried questions: stable_preferences" in raw_text
    assert "Attempts: 2" in raw_text
    assert "Answered on round: 2" in raw_text
    assert "snapshot_id=" in captured.out


def test_cli_migrate_fresh_uses_opencli_when_provider_is_supported(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    raw_dir = tmp_path / "agent_runs"
    calls = {"collected": None, "opencli_injected": [], "cdp_injected": []}

    class FakeOpenCliTransport:
        def probe(self):
            return TransportAttempt(name="opencli", ok=True, reason="opencli available")

        def supports_provider(self, provider_id: str) -> bool:
            return provider_id in {"gemini", "chatgpt"}

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            calls["collected"] = provider_id
            return _completed_responses(questions, "OpenCLI fresh answer")

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            calls["opencli_injected"].append((provider_id, prompt))
            return {"ok": True, "provider_id": provider_id, "url": f"opencli://{provider_id}/new"}

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            calls["cdp_injected"].append((provider_id, prompt))
            return {"ok": True, "provider_id": provider_id, "url": f"https://{provider_id}.test/new-chat"}

    monkeypatch.setattr("memorycollection.cli.OpenCliTransport", FakeOpenCliTransport)
    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)
    monkeypatch.setattr("memorycollection.cli.build_transfer_prompt", lambda *_args, **_kwargs: "x" * 40000)

    exit_code = main(
        [
            "migrate-fresh",
            "--store",
            str(store_path),
            "--source-provider",
            "gemini",
            "--target-provider",
            "chatgpt",
            "--raw-dir",
            str(raw_dir),
            "--prefer-opencli",
        ]
    )

    captured = capsys.readouterr()
    snapshot = JsonSnapshotStore(store_path).list()[0]
    assert exit_code == 0
    assert calls["collected"] == "gemini"
    assert [provider_id for provider_id, _ in calls["opencli_injected"]] == ["chatgpt"]
    assert calls["cdp_injected"] == []
    assert snapshot.metadata["transport"] == "opencli"
    assert snapshot.metadata["transport_attempts"][0]["name"] == "opencli"
    assert "transport=opencli\tok=true" in captured.out


def test_cli_migrate_fresh_uses_cdp_pipeline_by_default_with_trace_log(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    raw_dir = tmp_path / "agent_runs"
    calls = {"collected": None, "cdp_injected": []}

    class FakeOpenCliTransport:
        pass

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def status(self) -> dict:
            return {"ok": True, "endpoint": self.endpoint, "browser": "Chrome/1", "pages": []}

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            calls["collected"] = provider_id
            if self.progress_callback:
                self.progress_callback(
                    {"question_id": questions[0].id, "round": 1, "status": "submitting", "detail": ""}
                )
                self.progress_callback(
                    {"question_id": questions[0].id, "round": 1, "status": "completed", "detail": "accepted"}
                )
            return _completed_responses(questions, "CDP default fresh answer with enough detail")

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            calls["cdp_injected"].append((provider_id, prompt))
            return {"ok": True, "provider_id": provider_id, "url": f"https://{provider_id}.test/new-chat"}

    monkeypatch.setattr("memorycollection.cli.OpenCliTransport", FakeOpenCliTransport)
    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "migrate-fresh",
            "--store",
            str(store_path),
            "--source-provider",
            "gemini",
            "--target-provider",
            "chatgpt",
            "--target-provider",
            "deepseek",
            "--raw-dir",
            str(raw_dir),
        ]
    )

    captured = capsys.readouterr()
    snapshot = JsonSnapshotStore(store_path).list()[0]
    assert exit_code == 0
    assert calls["collected"] == "gemini"
    assert [provider_id for provider_id, _prompt in calls["cdp_injected"]] == ["chatgpt", "deepseek"]
    assert snapshot.metadata["transport"] == "cdp"
    assert snapshot.metadata["question_pack_version"] == "2026-05-18.memory-extraction-v5"
    assert snapshot.metadata["expected_question_count"] == 8
    assert "transport=cdp\tok=true" in captured.out
    assert "progress_step=1/8\tstage=initialize\tstatus=started" in captured.out
    assert "progress_step=4/8\tstage=snapshot_save\tstatus=completed" in captured.out
    assert "resume_hint=verify" in captured.out
    assert "resume_hint=inject\ttarget=chatgpt" in captured.out
    assert "resume_hint=inject\ttarget=deepseek" in captured.out
    pipeline_log_line = next(line for line in captured.out.splitlines() if line.startswith("pipeline_log="))
    pipeline_log = Path(pipeline_log_line.split("=", 1)[1])
    assert pipeline_log.exists()
    events = [json.loads(line) for line in pipeline_log.read_text(encoding="utf-8").splitlines()]
    completed = {(event["stage"], event["status"], event.get("provider_id")) for event in events}
    assert ("initialize", "completed", "gemini") in completed
    assert ("source_collect", "completed", "gemini") in completed
    assert ("snapshot_save", "completed", "gemini") in completed
    assert ("prompt_build", "completed", "chatgpt") in completed
    assert ("target_inject", "completed", "chatgpt") in completed
    assert ("prompt_build", "completed", "deepseek") in completed
    assert ("target_inject", "completed", "deepseek") in completed
    assert ("source_question", "submitting", "gemini") in completed
    assert ("source_question", "completed", "gemini") in completed
    source_question = next(event for event in events if event["stage"] == "source_question")
    assert source_question["details"]["question_id"] == "memory_index"
    assert events[-1]["stage"] == "finalize"
    assert events[-1]["status"] == "completed"


def test_cli_migrate_fresh_covers_requested_cdp_provider_matrices(tmp_path, capsys, monkeypatch):
    matrices = [
        ("kimi", ["chatgpt", "gemini", "deepseek", "doubao"]),
        ("chatgpt", ["gemini", "deepseek"]),
        ("doubao", ["deepseek"]),
    ]

    for index, (source_provider, target_providers) in enumerate(matrices):
        store_path = tmp_path / f"memory_store_{index}.json"
        raw_dir = tmp_path / f"agent_runs_{index}"
        calls = {"collected": None, "cdp_injected": [], "settings_imports": []}

        class FakeOpenCliTransport:
            pass

        class FakeCdpAutomationConnector:
            def __init__(self, endpoint: str, progress_callback=None):
                self.endpoint = endpoint
                self.progress_callback = progress_callback

            def status(self) -> dict:
                return {"ok": True, "endpoint": self.endpoint, "browser": "Chrome/1", "pages": []}

            def collect_question_pack(self, provider_id: str, questions: list) -> list:
                calls["collected"] = provider_id
                if self.progress_callback:
                    self.progress_callback(
                        {"question_id": questions[0].id, "round": 1, "status": "completed", "detail": "accepted"}
                    )
                return _completed_responses(questions, f"CDP {provider_id} matrix answer with enough detail")

            def inject_prompt(self, provider_id: str, prompt: str) -> dict:
                calls["cdp_injected"].append((provider_id, prompt))
                return {"ok": True, "provider_id": provider_id, "url": f"https://{provider_id}.test/new-chat"}

            def extract_saved_memories_from_settings(self, provider_id: str) -> dict:
                return {"ok": False, "provider_id": provider_id, "entries": [], "message": "settings export unavailable in matrix test"}

            def inject_saved_memories_via_settings(self, provider_id: str, import_text: str) -> dict:
                calls["settings_imports"].append((provider_id, import_text))
                return {"ok": False, "provider_id": provider_id, "message": "settings import unavailable in matrix test"}

        monkeypatch.setattr("memorycollection.cli.OpenCliTransport", FakeOpenCliTransport)
        monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

        argv = [
            "migrate-fresh",
            "--store",
            str(store_path),
            "--source-provider",
            source_provider,
            "--raw-dir",
            str(raw_dir),
            "--transport",
            "cdp",
        ]
        for target_provider in target_providers:
            argv.extend(["--target-provider", target_provider])

        exit_code = main(argv)
        captured = capsys.readouterr()
        snapshot = JsonSnapshotStore(store_path).list()[0]
        pipeline_log_line = next(line for line in captured.out.splitlines() if line.startswith("pipeline_log="))
        events = [json.loads(line) for line in Path(pipeline_log_line.split("=", 1)[1]).read_text(encoding="utf-8").splitlines()]

        assert exit_code == 0
        assert calls["collected"] == source_provider
        assert [provider_id for provider_id, _prompt in calls["cdp_injected"]] == target_providers
        assert snapshot.source_provider == source_provider
        assert snapshot.metadata["transport"] == "cdp"
        assert "transport=cdp\tok=true" in captured.out
        for target_provider in target_providers:
            assert ("prompt_build", "completed", target_provider) in {
                (event["stage"], event["status"], event.get("provider_id")) for event in events
            }
            assert ("target_inject", "completed", target_provider) in {
                (event["stage"], event["status"], event.get("provider_id")) for event in events
            }


def test_cli_migrate_fresh_trace_log_records_target_failure(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    raw_dir = tmp_path / "agent_runs"

    class FakeOpenCliTransport:
        pass

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def status(self) -> dict:
            return {"ok": True, "endpoint": self.endpoint, "browser": "Chrome/1", "pages": []}

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            return _completed_responses(questions, "CDP fresh answer with enough detail")

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            if provider_id == "deepseek":
                return {
                    "ok": False,
                    "provider_id": provider_id,
                    "url": "",
                    "message": "Prompt submission did not change the provider page.",
                }
            return {"ok": True, "provider_id": provider_id, "url": f"https://{provider_id}.test/new-chat"}

    monkeypatch.setattr("memorycollection.cli.OpenCliTransport", FakeOpenCliTransport)
    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "migrate-fresh",
            "--store",
            str(store_path),
            "--source-provider",
            "gemini",
            "--target-provider",
            "chatgpt",
            "--target-provider",
            "deepseek",
            "--raw-dir",
            str(raw_dir),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "target=deepseek\tok=false" in captured.out
    pipeline_log_line = next(line for line in captured.out.splitlines() if line.startswith("pipeline_log="))
    pipeline_log = Path(pipeline_log_line.split("=", 1)[1])
    events = [json.loads(line) for line in pipeline_log.read_text(encoding="utf-8").splitlines()]
    failure = next(
        event
        for event in events
        if event["stage"] == "target_inject" and event["status"] == "failed" and event.get("provider_id") == "deepseek"
    )
    assert "did not change" in failure["message"]
    assert events[-1]["stage"] == "finalize"
    assert events[-1]["status"] == "failed"


def test_cli_migrate_fresh_continues_after_target_injection_exception(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    raw_dir = tmp_path / "agent_runs"
    calls = {"injected": []}

    class FakeOpenCliTransport:
        pass

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def status(self) -> dict:
            return {"ok": True, "endpoint": self.endpoint, "browser": "Chrome/1", "pages": []}

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            return _completed_responses(questions, "CDP fresh answer with enough detail")

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            calls["injected"].append(provider_id)
            if provider_id == "deepseek":
                raise TimeoutError("target response timed out")
            return {"ok": True, "provider_id": provider_id, "url": f"https://{provider_id}.test/new-chat"}

    monkeypatch.setattr("memorycollection.cli.OpenCliTransport", FakeOpenCliTransport)
    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "migrate-fresh",
            "--store",
            str(store_path),
            "--source-provider",
            "gemini",
            "--target-provider",
            "deepseek",
            "--target-provider",
            "chatgpt",
            "--raw-dir",
            str(raw_dir),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert calls["injected"] == ["deepseek", "chatgpt"]
    assert "target=deepseek\tok=false" in captured.out
    assert "target=chatgpt\tok=true" in captured.out
    assert "resume_hint=inject\ttarget=deepseek" in captured.out
    assert "resume_hint=inject\ttarget=chatgpt" in captured.out

    pipeline_log_line = next(line for line in captured.out.splitlines() if line.startswith("pipeline_log="))
    events = [json.loads(line) for line in Path(pipeline_log_line.split("=", 1)[1]).read_text(encoding="utf-8").splitlines()]
    completed = {(event["stage"], event["status"], event.get("provider_id")) for event in events}
    assert ("target_inject", "failed", "deepseek") in completed
    assert ("target_inject", "completed", "chatgpt") in completed
    failure = next(
        event
        for event in events
        if event["stage"] == "target_inject" and event["status"] == "failed" and event.get("provider_id") == "deepseek"
    )
    assert "target response timed out" in failure["message"]
    assert events[-1]["stage"] == "finalize"
    assert events[-1]["status"] == "failed"


def test_cli_migrate_fresh_treats_settings_failures_as_nonfatal_incremental_stages(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    raw_dir = tmp_path / "agent_runs"

    class FakeOpenCliTransport:
        def extract_saved_memories_from_settings(self, provider_id: str) -> dict:
            return {
                "ok": False,
                "provider_id": provider_id,
                "entries": [],
                "checked_entries": ["Personalization", "Manage memories"],
                "message": "settings export unavailable in this session",
            }

        def inject_saved_memories_via_settings(self, provider_id: str, import_text: str) -> dict:
            return {
                "ok": False,
                "provider_id": provider_id,
                "message": "Gemini import controls are not visible",
                "checked_entries": ["Import memory"],
            }

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def status(self) -> dict:
            return {"ok": True, "endpoint": self.endpoint, "browser": "Chrome/1", "pages": []}

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            if self.progress_callback:
                self.progress_callback(
                    {"question_id": questions[0].id, "round": 1, "status": "completed", "detail": "accepted"}
                )
            return _completed_responses(questions, "CDP ChatGPT answer with enough detail")

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            return {"ok": True, "provider_id": provider_id, "url": f"https://{provider_id}.test/new-chat"}

    monkeypatch.setattr("memorycollection.cli.OpenCliTransport", FakeOpenCliTransport)
    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "migrate-fresh",
            "--store",
            str(store_path),
            "--source-provider",
            "chatgpt",
            "--target-provider",
            "gemini",
            "--target-provider",
            "deepseek",
            "--raw-dir",
            str(raw_dir),
        ]
    )

    captured = capsys.readouterr()
    snapshot = JsonSnapshotStore(store_path).list()[0]
    assert exit_code == 0
    assert snapshot.metadata["settings_memory"]["ok"] is False
    assert "settings_source=chatgpt\tok=false" in captured.out
    assert "settings_target=gemini\tok=false" in captured.out
    pipeline_log_line = next(line for line in captured.out.splitlines() if line.startswith("pipeline_log="))
    events = [json.loads(line) for line in Path(pipeline_log_line.split("=", 1)[1]).read_text(encoding="utf-8").splitlines()]
    assert any(event["stage"] == "source_settings" and event["status"] == "failed" for event in events)
    assert any(event["stage"] == "settings_import" and event["status"] == "failed" for event in events)
    assert events[-1]["stage"] == "finalize"
    assert events[-1]["status"] == "completed"


def test_cli_migrate_fresh_records_unavailable_source_settings_for_non_chatgpt(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    raw_dir = tmp_path / "agent_runs"
    calls = {"settings_extracts": []}

    class FakeOpenCliTransport:
        def probe(self):
            return TransportAttempt(name="opencli", ok=True, reason="opencli available")

        def supports_provider(self, provider_id: str) -> bool:
            return True

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            return _completed_responses(questions, "OpenCLI answer with enough detail for source settings status")

        def extract_saved_memories_from_settings(self, provider_id: str) -> dict:
            calls["settings_extracts"].append(provider_id)
            raise AssertionError("non-ChatGPT settings extractor should not be called")

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            return {"ok": True, "provider_id": provider_id, "url": f"opencli://{provider_id}/new"}

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def status(self) -> dict:
            return {"ok": True, "endpoint": self.endpoint, "browser": "Chrome/1", "pages": []}

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            return _completed_responses(questions, "CDP answer with enough detail for source settings status")

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            return {"ok": True, "provider_id": provider_id, "url": f"https://{provider_id}.test/new-chat"}

    monkeypatch.setattr("memorycollection.cli.OpenCliTransport", FakeOpenCliTransport)
    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "migrate-fresh",
            "--store",
            str(store_path),
            "--source-provider",
            "gemini",
            "--target-provider",
            "chatgpt",
            "--raw-dir",
            str(raw_dir),
        ]
    )

    captured = capsys.readouterr()
    snapshot = JsonSnapshotStore(store_path).list()[0]
    assert exit_code == 0
    assert calls["settings_extracts"] == []
    assert snapshot.metadata["settings_memory"]["ok"] is False
    assert "only configured for ChatGPT" in snapshot.metadata["settings_memory"]["message"]
    assert "settings_source=gemini\tok=false" in captured.out
    pipeline_log_line = next(line for line in captured.out.splitlines() if line.startswith("pipeline_log="))
    events = [json.loads(line) for line in Path(pipeline_log_line.split("=", 1)[1]).read_text(encoding="utf-8").splitlines()]
    assert any(event["stage"] == "source_settings" and event["status"] == "skipped" for event in events)


def test_cli_migrate_fresh_falls_back_to_cdp_when_opencli_runtime_fails_before_partial(
    tmp_path, capsys, monkeypatch
):
    store_path = tmp_path / "memory_store.json"
    raw_dir = tmp_path / "agent_runs"
    calls = {"opencli_collects": 0, "cdp_collects": 0}

    class FakeOpenCliTransport:
        def __init__(self):
            self.last_collection_report = None

        def probe(self):
            return TransportAttempt(name="opencli", ok=True, reason="opencli available")

        def supports_provider(self, provider_id: str) -> bool:
            return True

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            calls["opencli_collects"] += 1
            raise RuntimeError("OpenCLI browser could not activate a clean new chat")

        def extract_saved_memories_from_settings(self, provider_id: str) -> dict:
            raise AssertionError("non-ChatGPT settings extractor should not be called after CDP fallback")

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            return {"ok": True, "provider_id": provider_id, "url": f"opencli://{provider_id}/new"}

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def status(self) -> dict:
            return {"ok": True, "endpoint": self.endpoint, "browser": "Chrome/1", "pages": []}

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            calls["cdp_collects"] += 1
            return _completed_responses(questions, "CDP fallback answer with enough detail")

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            return {"ok": True, "provider_id": provider_id, "url": f"https://{provider_id}.test/new-chat"}

    monkeypatch.setattr("memorycollection.cli.OpenCliTransport", FakeOpenCliTransport)
    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "migrate-fresh",
            "--store",
            str(store_path),
            "--source-provider",
            "gemini",
            "--target-provider",
            "chatgpt",
            "--raw-dir",
            str(raw_dir),
            "--prefer-opencli",
        ]
    )

    captured = capsys.readouterr()
    snapshot = JsonSnapshotStore(store_path).list()[0]
    assert exit_code == 0
    assert calls == {"opencli_collects": 1, "cdp_collects": 1}
    assert snapshot.metadata["transport"] == "cdp"
    assert "transport=opencli\tok=false" in captured.out
    assert "transport=cdp\tok=true" in captured.out


def test_cli_migrate_fresh_refuses_cdp_fallback_for_incomplete_gemini_opencli_collection(
    tmp_path, monkeypatch
):
    store_path = tmp_path / "memory_store.json"
    raw_dir = tmp_path / "agent_runs"

    class FakeOpenCliTransport:
        def __init__(self):
            self.last_collection_report = None

        def probe(self):
            return TransportAttempt(name="opencli", ok=True, reason="opencli available")

        def supports_provider(self, provider_id: str) -> bool:
            return True

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            from memorycollection.automation.jobs import AutomationResponse

            return [
                AutomationResponse(
                    question_id=str(question.id),
                    question_text=question.text,
                    answer_text="",
                    status="failed",
                    error="No response captured",
                    captured_at="2026-05-18T00:00:00+00:00",
                )
                for question in questions
            ]

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str):
            raise AssertionError("CDP fallback should not be used for incomplete Gemini OpenCLI collection")

    monkeypatch.setattr("memorycollection.cli.OpenCliTransport", FakeOpenCliTransport)
    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "migrate-fresh",
            "--store",
            str(store_path),
            "--source-provider",
            "gemini",
            "--target-provider",
            "chatgpt",
            "--raw-dir",
            str(raw_dir),
            "--prefer-opencli",
        ]
    )

    assert exit_code == 1
    assert not store_path.exists()


def test_cli_migrate_fresh_runs_gemini_settings_import_after_prompt_injection(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    raw_dir = tmp_path / "agent_runs"
    calls = {"settings_imports": [], "prompt_injected": []}

    class FakeOpenCliTransport:
        def probe(self):
            return TransportAttempt(name="opencli", ok=True, reason="opencli available")

        def supports_provider(self, provider_id: str) -> bool:
            return provider_id == "gemini"

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            return _completed_responses(questions, "OpenCLI fresh answer with enough detail to pass validation")

        def inject_saved_memories_via_settings(self, provider_id: str, import_text: str, session_name: str | None = None) -> dict:
            calls["settings_imports"].append((provider_id, import_text, session_name))
            return {
                "ok": True,
                "provider_id": provider_id,
                "url": "https://gemini.google.com/app/settings",
                "message": "Imported memory through Gemini settings.",
            }

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            calls["prompt_injected"].append((provider_id, prompt))
            return {"ok": True, "provider_id": provider_id, "url": f"opencli://{provider_id}/new"}

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            calls["prompt_injected"].append((f"cdp:{provider_id}", prompt))
            return {"ok": True, "provider_id": provider_id, "url": f"https://{provider_id}.test/new-chat"}

    monkeypatch.setattr("memorycollection.cli.OpenCliTransport", FakeOpenCliTransport)
    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "migrate-fresh",
            "--store",
            str(store_path),
            "--source-provider",
            "gemini",
            "--target-provider",
            "gemini",
            "--raw-dir",
            str(raw_dir),
            "--prefer-opencli",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert [provider_id for provider_id, _prompt in calls["prompt_injected"]] == ["gemini"]
    assert calls["settings_imports"][0][0] == "gemini"
    assert "settings_target=gemini\tok=true" in captured.out


def test_cli_migrate_fresh_prefers_cdp_for_gemini_settings_import(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    raw_dir = tmp_path / "agent_runs"
    calls = {"cdp_settings_imports": [], "opencli_settings_imports": []}

    class FakeOpenCliTransport:
        def extract_saved_memories_from_settings(self, provider_id: str) -> dict:
            return {
                "ok": False,
                "provider_id": provider_id,
                "entries": [],
                "checked_entries": ["Manage memories"],
                "message": "settings export unavailable",
            }

        def inject_saved_memories_via_settings(self, provider_id: str, import_text: str, session_name: str | None = None) -> dict:
            calls["opencli_settings_imports"].append((provider_id, import_text, session_name))
            raise AssertionError("Gemini settings import should prefer CDP before OpenCLI")

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def status(self) -> dict:
            return {"ok": True, "endpoint": self.endpoint, "browser": "Chrome/1", "pages": []}

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            return _completed_responses(questions, "CDP ChatGPT answer with enough detail for Gemini settings import")

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            return {"ok": True, "provider_id": provider_id, "url": f"https://{provider_id}.test/new-chat"}

        def import_settings_memory(self, provider_id: str, import_text: str) -> dict:
            calls["cdp_settings_imports"].append((provider_id, import_text))
            return {
                "ok": True,
                "provider_id": provider_id,
                "url": "https://gemini.google.com/app",
                "message": "Imported memory through Gemini settings via CDP.",
            }

    monkeypatch.setattr("memorycollection.cli.OpenCliTransport", FakeOpenCliTransport)
    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "migrate-fresh",
            "--store",
            str(store_path),
            "--source-provider",
            "chatgpt",
            "--target-provider",
            "gemini",
            "--raw-dir",
            str(raw_dir),
            "--transport",
            "cdp",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert calls["cdp_settings_imports"]
    assert calls["cdp_settings_imports"][0][0] == "gemini"
    assert calls["opencli_settings_imports"] == []
    assert "settings_target=gemini\tok=true" in captured.out


def test_cli_migrate_fresh_augments_chatgpt_snapshot_with_settings_memory(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    raw_dir = tmp_path / "agent_runs"
    calls = {"opencli_collected": False, "cdp_settings": []}

    class FakeOpenCliTransport:
        def probe(self):
            return TransportAttempt(name="opencli", ok=True, reason="opencli available")

        def supports_provider(self, provider_id: str) -> bool:
            return provider_id == "chatgpt"

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            calls["opencli_collected"] = True
            return _completed_responses(questions, "OpenCLI sequential browser answer with enough detail to pass validation")

        def extract_saved_memories_from_settings(self, provider_id: str, session_name: str | None = None) -> dict:
            raise AssertionError("ChatGPT source settings extraction should use CDP even when chat collection uses OpenCLI")

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            return {"ok": True, "provider_id": provider_id, "url": f"opencli://{provider_id}/new"}

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def status(self) -> dict:
            return {"ok": True, "endpoint": self.endpoint, "browser": "Chrome/1", "pages": []}

        def extract_saved_memories_from_settings(self, provider_id: str) -> dict:
            calls["cdp_settings"].append(provider_id)
            return {
                "ok": True,
                "provider_id": provider_id,
                "entries": [
                    "Communication/work preferences: prefers high-information-density, precise answers.",
                    "Technical stack and tools: Python, PyTorch, Windows-first workflow.",
                ],
                "checked_entries": ["Personalization", "Manage memories"],
                "collected_at": "2026-05-17T01:02:03+00:00",
                "source": "chatgpt_personalization_manage_memory",
            }

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            return {"ok": True, "provider_id": provider_id, "url": f"https://{provider_id}.test/new-chat"}

    monkeypatch.setattr("memorycollection.cli.OpenCliTransport", FakeOpenCliTransport)
    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "migrate-fresh",
            "--store",
            str(store_path),
            "--source-provider",
            "chatgpt",
            "--target-provider",
            "deepseek",
            "--raw-dir",
            str(raw_dir),
            "--prefer-opencli",
        ]
    )

    captured = capsys.readouterr()
    snapshot = JsonSnapshotStore(store_path).list()[0]
    raw_file = raw_dir / snapshot.metadata["raw_file"].split("/")[-1]
    raw_text = raw_file.read_text(encoding="utf-8")

    assert exit_code == 0
    assert calls["opencli_collected"] is True
    assert calls["cdp_settings"] == ["chatgpt"]
    assert snapshot.metadata["transport"] == "opencli"
    assert snapshot.metadata["settings_memory"]["source"] == "chatgpt_personalization_manage_memory"
    assert snapshot.metadata["normalized_memory"]["source_settings_memory"] == [
        "Communication/work preferences: prefers high-information-density, precise answers.",
        "Technical stack and tools: Python, PyTorch, Windows-first workflow.",
    ]
    assert "## Source Settings Memory" in raw_text
    assert "Manage memories" in raw_text
    assert "settings_source=chatgpt\tok=true" in captured.out
    assert "transport=opencli\tok=true" in captured.out


def test_cli_migrate_fresh_extracts_chatgpt_settings_memory_through_cdp(tmp_path, capsys, monkeypatch):
    store_path = tmp_path / "memory_store.json"
    raw_dir = tmp_path / "agent_runs"
    calls = {"cdp_settings": [], "opencli_settings": []}

    class FakeOpenCliTransport:
        def extract_saved_memories_from_settings(self, provider_id: str, session_name: str | None = None) -> dict:
            calls["opencli_settings"].append(provider_id)
            raise AssertionError("ChatGPT source settings extraction should use CDP, not OpenCLI")

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def status(self) -> dict:
            return {"ok": True, "endpoint": self.endpoint, "browser": "Chrome/1", "pages": []}

        def collect_question_pack(self, provider_id: str, questions: list) -> list:
            return _completed_responses(questions, "CDP ChatGPT answer with enough detail for settings merge")

        def extract_saved_memories_from_settings(self, provider_id: str) -> dict:
            calls["cdp_settings"].append(provider_id)
            return {
                "ok": True,
                "provider_id": provider_id,
                "entries": [
                    "Communication/work preferences: prefers high-information-density, precise answers.",
                    "Technical stack and tools: Python, PyTorch, Windows-first workflow.",
                ],
                "checked_entries": ["Personalization", "Manage memories"],
                "collected_at": "2026-06-12T12:00:00+00:00",
                "source": "chatgpt_personalization_manage_memory",
                "url": "https://chatgpt.com/#settings/Personalization",
                "message": "Extracted 2 saved memories from ChatGPT settings via CDP.",
            }

        def inject_prompt(self, provider_id: str, prompt: str) -> dict:
            return {"ok": True, "provider_id": provider_id, "url": f"https://{provider_id}.test/new-chat"}

    monkeypatch.setattr("memorycollection.cli.OpenCliTransport", FakeOpenCliTransport)
    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "migrate-fresh",
            "--store",
            str(store_path),
            "--source-provider",
            "chatgpt",
            "--target-provider",
            "deepseek",
            "--raw-dir",
            str(raw_dir),
            "--transport",
            "cdp",
        ]
    )

    captured = capsys.readouterr()
    snapshot = JsonSnapshotStore(store_path).list()[0]

    assert exit_code == 0
    assert calls["cdp_settings"] == ["chatgpt"]
    assert calls["opencli_settings"] == []
    assert snapshot.metadata["settings_memory"]["ok"] is True
    assert snapshot.metadata["settings_memory"]["source"] == "chatgpt_personalization_manage_memory"
    assert snapshot.metadata["normalized_memory"]["source_settings_memory"] == [
        "Communication/work preferences: prefers high-information-density, precise answers.",
        "Technical stack and tools: Python, PyTorch, Windows-first workflow.",
    ]
    assert "settings_source=chatgpt\tok=true" in captured.out


def test_cli_migrate_fresh_reports_user_action_when_cdp_unavailable(tmp_path, capsys, monkeypatch):
    class FakeOpenCliTransport:
        def probe(self):
            return TransportAttempt(name="opencli", ok=False, reason="opencli binary not found")

    class FakeCdpAutomationConnector:
        def __init__(self, endpoint: str, progress_callback=None):
            self.endpoint = endpoint
            self.progress_callback = progress_callback

        def status(self) -> dict:
            raise RuntimeError(
                "USER_ACTION_REQUIRED\n"
                "Provider: Gemini\n"
                "Page: https://gemini.google.com/app\n"
                "What the user must do: complete login."
            )

    monkeypatch.setattr("memorycollection.cli.OpenCliTransport", FakeOpenCliTransport)
    monkeypatch.setattr("memorycollection.cli.CdpAutomationConnector", FakeCdpAutomationConnector)

    exit_code = main(
        [
            "migrate-fresh",
            "--store",
            str(tmp_path / "memory_store.json"),
            "--source-provider",
            "gemini",
            "--target-provider",
            "chatgpt",
            "--raw-dir",
            str(tmp_path / "agent_runs"),
            "--prefer-opencli",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "USER_ACTION_REQUIRED" in captured.err
