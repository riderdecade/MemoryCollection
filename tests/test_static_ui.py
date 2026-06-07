from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_static_ui_uses_memory_collection_brand_title():
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")

    assert "<h1>Memory Collection</h1>" in index
    assert "<h1>MemoryCollector</h1>" not in index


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


def test_static_ui_exposes_professional_memory_workbench_contract():
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    styles = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    assert "memoryWorkbench" in index
    assert "memorySearchInput" in index
    assert "selectedMemoryMeta" in index
    assert "saveStateIndicator" in index
    assert "searchQuery" in script
    assert "matchesSearchQuery" in script
    assert "renderSelectedMemoryMeta" in script
    assert "setSaveState" in script
    assert ".memory-workbench" in styles
    assert ".memory-search" in styles
    assert ".memory-detail-header" in styles
    assert ".danger-button" in styles


def test_static_ui_exposes_product_grade_interaction_contract():
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    styles = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    assert "memoryMobileModeToggle" in index
    assert "memorySummaryStats" in index
    assert "sourceAtlas" in index
    assert "mobileMode" in script
    assert "switchMobileMode" in script
    assert "confirmDiscardIfDirty" in script
    assert "renderMemorySummaryStats" in script
    assert "renderSourceAtlas" in script
    assert ".mobile-view-toggle" in styles
    assert ".memory-summary-grid" in styles
    assert ".source-atlas" in styles


def test_static_ui_exposes_editor_preview_and_metrics_contract():
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    styles = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    assert "editorModeToggle" in index
    assert "editorMetaBar" in index
    assert "editorPreviewPane" in index
    assert "editorMode" in script
    assert "switchEditorMode" in script
    assert "renderEditorPreview" in script
    assert "renderEditorMetrics" in script
    assert "handleEditorShortcut" in script
    assert "[hidden]" in styles
    assert ".editor-mode-toggle" in styles
    assert ".editor-meta-bar" in styles
    assert ".editor-preview-pane" in styles


def test_static_ui_constrains_desktop_memory_list_to_left_panel():
    styles = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    assert ".memory-index" in styles
    assert "grid-template-rows: auto auto auto auto auto auto minmax(0, 1fr)" in styles
    assert "overflow: hidden" in styles
    assert ".memory-record-list" in styles
    assert "min-height: 0" in styles
    assert "max-height: none" in styles


def test_static_ui_constrains_desktop_editor_to_viewport_panel():
    styles = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    assert ".memory-editor" in styles
    assert "grid-template-rows: auto auto minmax(0, 1fr) auto" in styles
    assert "height: calc(100vh - 132px)" in styles
    assert "max-height: calc(100vh - 132px)" in styles
    assert ".editor-write-pane" in styles
    assert ".editor-preview-pane" in styles
    assert "overflow: auto" in styles
    assert ".memory-editor[data-editor-mode=\"preview\"] .memory-actions" not in styles
