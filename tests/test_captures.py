from memorycollection.automation.jobs import AutomationResponse
from memorycollection.captures import render_capture_markdown
from memorycollection.question_packs import get_question_pack


def test_render_capture_markdown_is_readable_timestamped_utf8():
    pack = get_question_pack("chatgpt")
    responses = [
        AutomationResponse(
            question_id=pack.questions[0].id,
            question_text=pack.questions[0].text,
            answer_text="用户正在升级 MemoryCollection，需要 OpenCLI 优先和 CDP 兜底。",
            status="completed",
        )
    ]

    markdown = render_capture_markdown(
        provider_id="chatgpt",
        provider_name="ChatGPT",
        transport="cdp",
        migration_run_id="run-123",
        question_pack_id=pack.id,
        question_pack_version=pack.version,
        responses=responses,
        collection_started_at="2026-05-16T08:00:00+00:00",
        collection_completed_at="2026-05-16T08:03:00+00:00",
    )

    assert markdown.startswith("# ChatGPT Memory Capture")
    assert "Migration run id: run-123" in markdown
    assert "Transport: cdp" in markdown
    assert "Question pack: full_memory" in markdown
    assert f"Question pack version: {pack.version}" in markdown
    assert "Collection started at: 2026-05-16T08:00:00+00:00" in markdown
    assert "Collection completed at: 2026-05-16T08:03:00+00:00" in markdown
    assert "Completed questions: 1 / 1" in markdown
    assert f"Question id: {pack.questions[0].id}" in markdown
    assert f"Category: {pack.questions[0].category}" in markdown
    assert pack.questions[0].text in markdown
    assert "用户正在升级 MemoryCollection" in markdown
    assert "鐠" not in markdown
    assert "閳" not in markdown


def test_render_capture_markdown_keeps_failed_sections_and_errors():
    pack = get_question_pack("gemini")
    responses = [
        AutomationResponse(
            question_id=pack.questions[0].id,
            question_text=pack.questions[0].text,
            answer_text="",
            status="failed",
            error="USER_ACTION_REQUIRED: login needed",
        )
    ]

    markdown = render_capture_markdown(
        provider_id="gemini",
        provider_name="Gemini",
        transport="opencli",
        migration_run_id="run-456",
        question_pack_id=pack.id,
        question_pack_version=pack.version,
        responses=responses,
        collection_started_at="2026-05-16T09:00:00+00:00",
        collection_completed_at="2026-05-16T09:01:00+00:00",
    )

    assert "Completed questions: 0 / 1" in markdown
    assert "Status: failed" in markdown
    assert "Error: USER_ACTION_REQUIRED: login needed" in markdown
    assert pack.questions[0].text in markdown
