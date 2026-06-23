from pathlib import Path

from memorycollection import verification
from memorycollection.web_llm import verification as web_llm_verification
from memorycollection.models import MemorySnapshot
from memorycollection.storage import JsonSnapshotStore
from memorycollection.verification import (
    default_chrome_path,
    verify_cdp_endpoint,
    verify_environment,
    verify_snapshot_artifacts,
    verify_snapshot_freshness,
)


def _snapshot(tmp_path: Path) -> MemorySnapshot:
    memory_file = tmp_path / "chatgpt_exact_answers.md"
    memory_file.write_text(
        "# Exact Extracted Answers\n\n### Exact Model Answer\n\nActual assistant reply.\n",
        encoding="utf-8",
    )
    transfer_file = tmp_path / "chatgpt_transfer_package.md"
    transfer_file.write_text(
        "# Transfer Package\n\n## Dialogue-Derived Answers\n\n### stable_preferences\n\nActual assistant reply.\n",
        encoding="utf-8",
    )
    pure_memory_file = tmp_path / "chatgpt_pure_memory.md"
    pure_memory_file.write_text(
        "# Pure Memory Package\n\n## Durable Memory\n\n### Stable Preferences\n- Actual assistant reply.\n",
        encoding="utf-8",
    )
    return MemorySnapshot(
        id="snap-1",
        source_provider="chatgpt",
        capture_method="web_automation",
        title="ChatGPT automated memory sweep",
        raw_text="raw",
        summary="raw",
        tags=["automation"],
        created_at="2026-05-18T08:00:00+00:00",
        metadata={
            "memory_file": str(memory_file),
            "transfer_package_file": str(transfer_file),
            "pure_memory_file": str(pure_memory_file),
        },
    )


def test_verify_environment_reports_missing_opencli_and_chrome_path():
    results = verify_environment(
        chrome_path=r"D:\missing\chrome.exe",
        binary_finder=lambda _: None,
    )

    by_name = {result.name: result for result in results}
    assert by_name["opencli"].ok is False
    assert by_name["chrome"].ok is False


def test_verify_cdp_endpoint_failure_includes_debug_chrome_next_step(monkeypatch):
    def fake_urlopen(*_args, **_kwargs):
        raise OSError("connection refused")

    monkeypatch.setattr(web_llm_verification, "urlopen", fake_urlopen)

    results = verify_cdp_endpoint("http://127.0.0.1:9222")

    assert results[0].ok is False
    assert "start debug Chrome" in results[0].detail
    assert "start_debug_chrome.ps1" in results[0].detail


def test_verify_snapshot_artifacts_accepts_clean_exact_answers_and_transfer_package(tmp_path):
    snapshot = _snapshot(tmp_path)

    results = verify_snapshot_artifacts(snapshot)

    assert all(result.ok for result in results)


def test_verify_snapshot_artifacts_skips_missing_optional_artifact_metadata():
    snapshot = MemorySnapshot(
        id="snap-manual",
        source_provider="chatgpt",
        capture_method="manual_paste",
        title="Manual memory snapshot",
        raw_text="Manual capture text.",
        summary="Manual capture text.",
        tags=[],
        created_at="2026-05-18T08:00:00+00:00",
        metadata={},
    )

    results = verify_snapshot_artifacts(snapshot)

    assert results == []


def test_verify_snapshot_artifacts_rejects_ui_noise_in_exact_answers(tmp_path):
    snapshot = _snapshot(tmp_path)
    Path(snapshot.metadata["memory_file"]).write_text(
        "# Exact Extracted Answers\n\n### Exact Model Answer\n\nwindow.__oai noisy echo\n",
        encoding="utf-8",
    )

    results = verify_snapshot_artifacts(snapshot)

    by_name = {result.name: result for result in results}
    assert by_name["exact_answers_noise"].ok is False


def test_verify_snapshot_artifacts_rejects_meta_non_answer_in_exact_answers(tmp_path):
    snapshot = _snapshot(tmp_path)
    Path(snapshot.metadata["memory_file"]).write_text(
        "# Exact Extracted Answers\n\n### Exact Model Answer\n\n必要更正：这条消息没有包含具体问题本体。\n",
        encoding="utf-8",
    )

    results = verify_snapshot_artifacts(snapshot)

    by_name = {result.name: result for result in results}
    assert by_name["exact_answers_noise"].ok is False


def test_verify_snapshot_artifacts_rejects_no_response_placeholder_in_exact_answers(tmp_path):
    snapshot = _snapshot(tmp_path)
    Path(snapshot.metadata["memory_file"]).write_text(
        "# Exact Extracted Answers\n\n### Exact Model Answer\n\n💬 [NO RESPONSE] No Gemini response within 60s.\n",
        encoding="utf-8",
    )

    results = verify_snapshot_artifacts(snapshot)

    by_name = {result.name: result for result in results}
    assert by_name["exact_answers_noise"].ok is False


def test_verify_snapshot_artifacts_rejects_noise_in_pure_memory_package(tmp_path):
    snapshot = _snapshot(tmp_path)
    Path(snapshot.metadata["pure_memory_file"]).write_text(
        "# Pure Memory Package\n\n## Durable Memory\n\n- Thinking\n",
        encoding="utf-8",
    )

    results = verify_snapshot_artifacts(snapshot)

    by_name = {result.name: result for result in results}
    assert by_name["pure_memory_noise"].ok is False


def test_default_chrome_path_returns_macos_app_on_darwin(monkeypatch):
    monkeypatch.setattr(verification.platform, "system", lambda: "Darwin")

    assert default_chrome_path() == "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def test_default_chrome_path_returns_windows_program_files_on_windows(monkeypatch):
    monkeypatch.setattr(verification.platform, "system", lambda: "Windows")

    assert default_chrome_path() == r"C:\Program Files\Google\Chrome\Application\chrome.exe"


def test_default_chrome_path_returns_linux_chromium_candidate(monkeypatch):
    monkeypatch.setattr(verification.platform, "system", lambda: "Linux")

    assert default_chrome_path().startswith("/usr/bin/")


def test_verify_environment_reports_chrome_present_when_path_exists(tmp_path):
    fake_chrome = tmp_path / "chrome"
    fake_chrome.write_text("x")

    results = verify_environment(
        chrome_path=str(fake_chrome),
        binary_finder=lambda _: None,
    )

    by_name = {result.name: result for result in results}
    assert by_name["chrome"].ok is True
    assert by_name["chrome"].detail == str(fake_chrome)


def test_verify_snapshot_freshness_rejects_stale_snapshot(tmp_path):
    store = JsonSnapshotStore(tmp_path / "memory_store.json")
    older = _snapshot(tmp_path)
    newer = older.model_copy(
        update={
            "id": "snap-2",
            "created_at": "2026-05-18T09:00:00+00:00",
        }
    )
    store.save(older)
    store.save(newer)

    results = verify_snapshot_freshness(older, store)

    assert results[0].ok is False
