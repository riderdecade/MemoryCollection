from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]


def test_static_ui_uses_memory_collection_brand_title():
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")

    assert "<title>MemoryCollection</title>" in index
    assert "<h1>MemoryCollection</h1>" in index
    assert ("Memory" + "Collector") not in index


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

    assert "demoModeToggle" in index
    assert "memorySignalRail" in index
    assert "Unified Memory Control Plane" in index
    assert "memorySummaryStats" in index
    assert "sourceAtlas" in index
    assert "demoMode" in script
    assert "switchDemoMode" in script
    assert "renderMemorySignalRail" in script
    assert "confirmDiscardIfDirty" in script
    assert "renderMemorySummaryStats" in script
    assert "renderSourceAtlas" in script
    assert ".desktop-demo-shell" in styles
    assert ".demo-command-center" in styles
    assert ".memory-signal-rail" in styles
    assert ".memory-summary-grid" in styles
    assert ".source-atlas" in styles


def test_static_ui_uses_customer_ready_desktop_positioning_copy():
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    styles = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    assert "AI Memory Operations Platform" in index
    assert "Unify memory across foundation models, apps, and agent ecosystems." in index
    assert "Unified Memory Control Plane" in index
    assert "Trusted memory for every AI workflow." in index
    assert "Capture, audit, and hand off durable context across models, apps, and ecosystems" in index
    assert "Investor Demo Console" not in index
    assert "One local console for captured memory" not in index
    assert "AI conversations" not in index
    assert ".hero-proof-strip" in styles
    assert ".demo-command-copy h2" in styles
    assert "font-size: 22px" in styles
    assert "aspect-ratio: 16 / 9" in styles
    assert ".recording-frame" in styles


def test_static_ui_uses_english_date_formatting_for_product_copy():
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")

    assert 'locale: "en-US"' in script
    assert 'locale: "zh-CN"' in script
    assert "currentLocale()" in script
    assert "undefined, { month: \"short\", day: \"numeric\" }" not in script


def test_static_ui_exposes_corner_language_selector_defaulting_to_english():
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    styles = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    assert 'id="languageSelect"' in index
    assert 'option value="en" selected' in index
    assert 'option value="zh"' in index
    assert 'languageSelect: document.querySelector("#languageSelect")' in script
    assert 'language: "en"' in script
    assert ".language-selector" in styles


def test_static_ui_has_professional_bilingual_ui_copy_without_translating_records():
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")

    assert "const translations" in script
    assert '"AI Memory Operations Platform"' in script
    assert '"AI 记忆运营平台"' in script
    assert '"Trusted memory for every AI workflow."' in script
    assert '"可信记忆，贯穿每一个 AI 工作流。"' in script
    assert "applyLanguage()" in script
    assert "setLanguage(" in script
    assert "escapeHtml(recordTitle(record))" in script
    assert "escapeHtml(record.summary || record.text || t(\"record.noSummary\"))" in script
    assert "t(record.title" not in script
    assert "t(record.summary" not in script
    assert "t(record.text" not in script


def test_static_ui_language_switch_preserves_dynamic_selected_record_title():
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")

    assert "delete elements.selectedMemoryTitle.dataset.i18n" in script
    assert 'elements.selectedMemoryTitle.dataset.i18n = "editor.noSelectionTitle"' in script


def test_static_ui_uses_short_professional_signal_labels():
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    styles = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    assert '"local records"' in script
    assert '"active sources"' in script
    assert '"latest record"' in script
    assert '"traceable text"' in script
    assert "records under local control" not in script
    assert "latest captured memory" not in script
    assert ".signal-card em" in styles
    assert "white-space: nowrap" not in styles[styles.index(".signal-card em") : styles.index(".signal-card small {")]


def test_static_ui_uses_metric_tiles_for_memory_summary_spacing():
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    styles = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    assert 'class="summary-metric"' in script
    assert 'class="summary-metric-label"' in script
    assert 'class="summary-metric-value"' in script
    assert ".summary-metric" in styles
    assert "grid-template-columns: repeat(3, minmax(118px, 1fr))" in styles
    assert "gap: 8px" in styles
    assert "border-left: 1px solid var(--line)" not in styles[styles.index(".memory-summary-grid") : styles.index(".memory-search")]


def test_static_ui_uses_professional_workspace_labels():
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")

    assert "Record Workspace" in index
    assert "Record Cockpit" not in index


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
    memory_index_block = re.search(r"\.memory-index \{(?P<body>.*?)\n\}", styles, re.DOTALL).group("body")
    record_list_block = re.search(r"\.memory-record-list \{(?P<body>.*?)\n\}", styles, re.DOTALL).group("body")
    assert "grid-template-rows: auto auto auto auto auto auto auto" in memory_index_block
    assert "overflow: auto" in memory_index_block
    assert "overflow: hidden" in styles
    assert ".memory-record-list" in styles
    assert "min-height: 0" in styles
    assert "overflow: visible" in record_list_block
    assert "max-height: none" in styles


def test_static_ui_wraps_app_in_fixed_recording_frame():
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    styles = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    assert 'class="recording-frame"' in index
    assert "aspect-ratio: 16 / 9" in styles
    assert "width: min(100vw, calc(100vh * 16 / 9))" in styles
    assert "height: min(100vh, calc(100vw * 9 / 16))" in styles
    assert "overflow: hidden" in styles[styles.index(".recording-frame") : styles.index(".topbar")]


def test_static_ui_constrains_desktop_editor_to_recording_frame_panel():
    styles = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    assert ".memory-editor" in styles
    assert "grid-template-rows: auto auto minmax(0, 1fr) auto" in styles
    assert "height: 100%" in styles[styles.index(".memory-editor") : styles.index(".panel-heading")]
    assert "max-height: 100%" in styles[styles.index(".memory-editor") : styles.index(".panel-heading")]
    assert ".editor-write-pane" in styles
    assert ".editor-preview-pane" in styles
    assert "overflow: auto" in styles
    assert ".memory-editor[data-editor-mode=\"preview\"] .memory-actions" not in styles
