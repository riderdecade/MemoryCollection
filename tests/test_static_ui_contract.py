from __future__ import annotations

from memorycollection.local_env import PROJECT_ROOT


def test_static_ui_is_memory_library_only():
    html = (PROJECT_ROOT / "static" / "index.html").read_text(encoding="utf-8")
    js = (PROJECT_ROOT / "static" / "app.js").read_text(encoding="utf-8")

    assert 'id="memoryLibrary"' in html
    assert 'id="memorySourceFilter"' in html
    assert 'id="memoryTimeFilter"' in html
    assert 'id="memoryGroupMode"' in html
    assert 'id="memoryRecordList"' in html
    assert 'id="memoryEditorForm"' in html
    assert "Memory Library" in html
    assert "Agent-Assisted Migration" not in html
    assert "Linked Apps" not in html
    assert "Manual Capture" not in html
    assert "Handoff Prompt" not in html
    assert "/api/memory-library/records?include_text=false" in js
    assert "/api/memory-library/records/${encodeURIComponent(memoryId)}" in js
    assert "created_at" in js
    assert "source_id" in js
    assert "/api/providers" not in js
    assert "/api/integrations" not in js
    assert "/api/snapshots" not in js


def test_static_ui_collect_does_not_hardcode_memory_query_for_all_integrations():
    js = (PROJECT_ROOT / "static" / "app.js").read_text(encoding="utf-8")

    assert 'query: "memory"' not in js
