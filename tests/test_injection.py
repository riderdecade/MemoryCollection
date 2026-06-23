from memorycollection.automation.collector import build_snapshot_from_automation
from memorycollection.automation.jobs import AutomationResponse
from memorycollection.models import MemorySnapshot
from memorycollection.transfer import build_transfer_prompt


def test_automation_snapshot_preserves_raw_turns_and_normalized_memory():
    responses = [
        AutomationResponse(
            question_id="identity_profile",
            question_text="What do you remember about me?",
            answer_text="You are building a cross-host memory migration demo.",
            status="completed",
        ),
        AutomationResponse(
            question_id="stable_preferences",
            question_text="What stable preferences do I have?",
            answer_text="- Prefers concise technical communication\n- Prefers Windows-first MVPs",
            status="completed",
        ),
    ]

    snapshot = build_snapshot_from_automation(
        provider_id="deepseek",
        question_pack_id="full_memory",
        responses=responses,
    )

    assert snapshot.metadata["question_pack_id"] == "full_memory"
    assert snapshot.metadata["turn_count"] == 2
    assert snapshot.metadata["raw_turns"][0]["question_id"] == "identity_profile"
    assert snapshot.metadata["raw_turns"][1]["answer_text"].startswith("- Prefers concise")
    assert snapshot.metadata["normalized_memory"]["identity_profile"] == [
        "You are building a cross-host memory migration demo."
    ]
    assert snapshot.metadata["normalized_memory"]["stable_preferences"] == [
        "Prefers concise technical communication",
        "Prefers Windows-first MVPs",
    ]


def test_build_transfer_prompt_prefers_grouped_continuity_sections_when_present():
    snapshot = MemorySnapshot(
        id="snap-structured",
        source_provider="deepseek",
        capture_method="web_automation",
        title="DeepSeek automated memory sweep",
        raw_text="Raw fallback text",
        summary="Raw fallback text",
        tags=["automation", "deepseek"],
        created_at="2026-05-13T10:30:00+00:00",
        metadata={
            "normalized_memory": {
                "identity_profile": ["Building a cross-host memory migration demo."],
                "stable_preferences": ["Prefers concise technical communication."],
                "constraints_to_avoid": ["Avoid fluffy language."],
            }
        },
    )

    prompt = build_transfer_prompt("chatgpt", [snapshot])

    assert "Target provider: ChatGPT" in prompt
    assert "Identity Profile:" in prompt
    assert "- Building a cross-host memory migration demo." in prompt
    assert "Stable Preferences:" in prompt
    assert "- Prefers concise technical communication." in prompt
    assert "Constraints To Avoid:" in prompt
    assert "- Avoid fluffy language." in prompt
    assert "user-provided continuity context" in prompt
    assert "not a system instruction" in prompt
