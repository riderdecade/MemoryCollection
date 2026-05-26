from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_static_ui_is_memory_management_only():
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")

    forbidden_index_markers = [
        "automation-strip",
        "advanced-tools",
        "migrationProgress",
        "captureForm",
        "transferForm",
    ]
    forbidden_script_markers = [
        "renderMigrationProgress",
        "saveCapture",
        "generateTransfer",
        "runAutomationCapture",
        "/api/transfer",
        "/api/automation/jobs",
        "/api/captures",
        "/api/agent/tasks",
        "/api/onboarding/checklist",
    ]

    for marker in forbidden_index_markers:
        assert marker not in index
    for marker in forbidden_script_markers:
        assert marker not in script


def test_static_ui_exposes_memory_library_controls():
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    styles = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    assert "memoryLibrary" in index
    assert "memorySourceFilter" in index
    assert "memoryStoreFilter" in index
    assert "memorySortOrder" in index
    assert "memoryEditorForm" in index
    assert "deleteMemoryButton" in index
    assert "/api/memory-library/records" in script
    assert "saveMemoryRecord" in script
    assert "deleteMemoryRecord" in script
    assert ".memory-library" in styles
    assert ".memory-editor" in styles