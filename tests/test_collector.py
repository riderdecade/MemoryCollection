import pytest

from memorycollector.automation.collector import build_snapshot_from_automation, validate_complete_responses
from memorycollector.automation.jobs import AutomationResponse
from memorycollector.question_packs import get_question_pack


def test_validate_complete_responses_rejects_no_response_placeholders():
    pack = get_question_pack("gemini")
    responses = [
        AutomationResponse(
            question_id=question.id,
            question_text=question.text,
            answer_text="💬 [NO RESPONSE] No Gemini response within 60s.",
            status="completed",
        )
        for question in pack.questions
    ]

    with pytest.raises(ValueError, match="low_quality="):
        validate_complete_responses(pack.questions, responses)


def test_build_snapshot_from_automation_stores_pure_memory_package():
    responses = [
        AutomationResponse(
            question_id="stable_preferences",
            question_text="prefs",
            answer_text=(
                "- Prefers concise technical summaries.\n"
                "- checked_entries: memory settings\n"
                "- Prefers concise technical summaries."
            ),
            status="completed",
        ),
        AutomationResponse(
            question_id="active_projects",
            question_text="projects",
            answer_text="- Building MemoryCollector as an extensible migration tool.",
            status="completed",
        ),
    ]

    snapshot = build_snapshot_from_automation("chatgpt", "full_memory", responses)

    assert snapshot.metadata["pure_memory"]["version"]
    assert [item["text"] for item in snapshot.metadata["pure_memory"]["items"]] == [
        "Prefers concise technical summaries.",
        "Building MemoryCollector as an extensible migration tool.",
    ]
    assert "# Pure Memory Package" in snapshot.metadata["pure_memory_package"]
    assert "checked_entries" not in snapshot.metadata["pure_memory_package"]
