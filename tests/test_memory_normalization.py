from memorycollection.automation.jobs import AutomationResponse
from memorycollection.memory_normalization import build_pure_memory_bundle, render_pure_memory_package


def test_build_pure_memory_bundle_filters_ui_and_meta_noise():
    responses = [
        AutomationResponse(
            question_id="stable_preferences",
            question_text="prefs",
            answer_text=(
                "- Prefers concise engineering summaries.\n"
                "- Thinking\n"
                "- Gemini can make mistakes\n"
                "- You said: repeat the prompt\n"
                "- EMPTY\n"
                "- Checked entries: memory settings\n"
                "- Prefers concise engineering summaries.\n"
            ),
            status="completed",
        ),
        AutomationResponse(
            question_id="memory_self_check",
            question_text="self check",
            answer_text="This is an extraction coverage note, not a durable user memory.",
            status="completed",
        ),
    ]

    bundle = build_pure_memory_bundle(responses)

    assert [item.text for item in bundle.items] == ["Prefers concise engineering summaries."]
    assert bundle.noise_removed_count >= 5
    assert bundle.source_question_ids == ["stable_preferences"]


def test_render_pure_memory_package_is_structured_and_content_only():
    bundle = build_pure_memory_bundle(
        [
            AutomationResponse(
                question_id="active_projects",
                question_text="projects",
                answer_text="- Building MemoryCollection provider-profile architecture.",
                status="completed",
            )
        ]
    )

    package = render_pure_memory_package(
        provider_id="chatgpt",
        question_pack_id="full_memory",
        created_at="2026-05-20T00:00:00+00:00",
        bundle=bundle,
    )

    assert package.startswith("# Pure Memory Package")
    assert "## Working Context" in package
    assert "Building MemoryCollection provider-profile architecture." in package
    assert "Exact Question" not in package
    assert "Thinking" not in package