from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_static_ui_exposes_memory_library_workspace():
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    styles = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    assert "memoryLibrary" in index
    assert "memorySourceFilter" in index
    assert "memoryTimeFilter" in index
    assert "memoryGroupMode" in index
    assert "memoryRecordList" in index
    assert "memoryEditorForm" in index
    assert "loadMemoryRecords" in script
    assert "renderMemoryRecordGroups" in script
    assert "filterMemoryRecords" in script
    assert "saveMemoryRecord" in script
    assert "deleteMemoryRecord" in script
    assert "/api/memory-library/records" in script
    assert ".memory-layout" in styles
    assert ".memory-library-toolbar" in styles
    assert ".memory-record-group" in styles
    assert ".memory-record-row" in styles


def test_static_ui_exposes_memory_library_visual_editor():
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    styles = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    assert "memoryLibrary" in index
    assert "memoryRecordList" in index
    assert "memoryEditorEmpty" in index
    assert "refreshMemoryLibrary" in script
    assert "/api/memory-library/records" in script
    assert "saveMemoryRecord" in script
    assert "deleteMemoryRecord" in script
    assert ".memory-library" in styles
    assert ".memory-editor" in styles