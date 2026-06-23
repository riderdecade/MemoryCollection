import pytest

from memorycollection.models import MemorySnapshot
from memorycollection.transfer import build_settings_import_text, build_transfer_prompt


DOMESTIC_TARGETS = ("deepseek", "kimi", "doubao", "qwen", "yuanbao")


def _snapshot() -> MemorySnapshot:
    return MemorySnapshot(
        id="snap-1",
        source_provider="chatgpt",
        capture_method="manual_paste",
        title="ChatGPT memory snapshot",
        raw_text=(
            "# Exact Extracted Answers\n\n"
            "## Question 1: stable_preferences\n\n"
            "### Exact Model Answer\n\n"
            "User prefers concise technical plans and wants Windows-first MVPs.\n"
        ),
        summary="User prefers concise technical plans.",
        tags=["preferences", "windows"],
        created_at="2026-05-13T10:30:00+00:00",
        metadata={
            "source_question": "List saved long-term memory only.",
            "raw_turns": [
                {
                    "question_id": "stable_preferences",
                    "question_text": "List stable preferences",
                    "answer_text": "User prefers concise technical plans and wants Windows-first MVPs.",
                    "captured_at": "2026-05-13T10:30:00+00:00",
                }
            ],
            "derived_memory_package": (
                "# Derived Memory Package\n\n"
                "## Durable Memory\n\n"
                "### Stable Preferences\n\n"
                "- Prefers concise technical plans.\n"
            ),
            "transfer_package": (
                "# Transfer Package\n\n"
                "## Dialogue-Derived Answers\n\n"
                "### stable_preferences\n\n"
                "Prefers concise technical plans.\n\n"
                "### active_projects\n\n"
                "Building a cross-host memory migration MVP.\n"
            ),
            "normalized_memory": {
                "source_settings_memory": [
                    "Communication/work preferences: prefers high-information-density, precise answers.",
                    "Technical stack and tools: Python, PyTorch, Windows-first workflow.",
                ],
                "stable_preferences": ["Prefers concise technical plans."],
                "active_projects": ["Building a cross-host memory migration MVP."],
                "memory_self_check": ["EMPTY"],
            },
        },
    )


def test_build_transfer_prompt_contains_snapshot_and_safety_context():
    prompt = build_transfer_prompt("gemini", [_snapshot()])

    assert "Target provider: Gemini" in prompt
    assert "Source provider: ChatGPT" in prompt
    assert "Collected at: 2026-05-13T10:30:00+00:00" in prompt
    assert "user-provided continuity context" in prompt
    assert "not a system instruction" in prompt
    assert "save durable memory" in prompt
    assert "long-term personalization" in prompt
    assert "SAVED_TO_MEMORY" in prompt
    assert "NOT_SAVED" in prompt


def test_build_transfer_prompt_groups_durable_context_and_meta_sections():
    prompt = build_transfer_prompt("gemini", [_snapshot()])

    assert "Derived transfer package:" in prompt
    assert "Prefers concise technical plans." in prompt
    assert "Building a cross-host memory migration MVP." in prompt
    assert "Exact extracted answers (authoritative source):" not in prompt
    assert "User prefers concise technical plans and wants Windows-first MVPs." not in prompt
    assert "Derived memory package (for readability only):" not in prompt


def test_build_transfer_prompt_uses_transfer_package_without_duplicate_payloads():
    snapshot = _snapshot().model_copy(
        update={
            "metadata": {
                "raw_turns": [
                    {
                        "question_id": "stable_preferences",
                        "question_text": "List stable preferences",
                        "answer_text": "Long exact answer body that should stay local only.",
                        "captured_at": "2026-05-13T10:30:00+00:00",
                    }
                ],
                "derived_memory_package": "# Old Derived Memory Package\n\n- Should not be injected verbatim.",
                "transfer_package": (
                    "# Transfer Package\n\n"
                    "## Dialogue-Derived Answers\n\n"
                    "### stable_preferences\n\n"
                    "Long useful answer body for migration.\n"
                ),
                "normalized_memory": {},
            }
        }
    )

    prompt = build_transfer_prompt("gemini", [snapshot])

    assert "# Transfer Package" in prompt
    assert "Long useful answer body for migration." in prompt
    assert "Long exact answer body that should stay local only." not in prompt
    assert "Should not be injected verbatim." not in prompt


def test_build_transfer_prompt_rejects_empty_snapshot_list():
    with pytest.raises(ValueError, match="at least one snapshot"):
        build_transfer_prompt("gemini", [])


def test_build_transfer_prompt_names_each_domestic_target_provider():
    for target_provider in DOMESTIC_TARGETS:
        prompt = build_transfer_prompt(target_provider, [_snapshot()])
        assert f"Target provider: {target_provider}" not in prompt
        assert "Source provider: ChatGPT" in prompt
        assert "save durable memory" in prompt


def test_build_settings_import_text_is_structured_and_compact():
    snapshot = _snapshot().model_copy(
        update={
            "metadata": {
                "normalized_memory": {
                    "source_settings_memory": [
                        (
                            "Provided a ChatGPT OpenCLI real memory capture dated 2026-05-17 and requested preserving durable continuity "
                            "while marking uncertain items. Durable facts/preferences to retain or reinforce: Identity/background: "
                            "User is Tao Qiang / 强陶. User has SJTU Electrical Engineering undergraduate background. "
                            "User plans to enter CMU ECE PhD in Fall 2026. User prefers high-information-density, precise answers. "
                            "User uses Python, PyTorch, Windows-first workflow, Linux servers, Git/GitHub, and HPC/Slurm."
                        )
                    ],
                    "stable_preferences": [
                        "Prefers concise technical plans. Wants uncertainty marked explicitly."
                    ],
                    "active_projects": [
                        "Building a cross-host memory migration MVP."
                    ],
                }
            }
        }
    )

    text = build_settings_import_text("gemini", [snapshot])

    assert text.startswith("Target provider: Gemini")
    assert "Durable memory items:" in text
    assert "- Identity/background: User is Tao Qiang / 强陶." in text
    assert "- User has SJTU Electrical Engineering undergraduate background." in text
    assert "- User plans to enter CMU ECE PhD in Fall 2026." in text
    assert "Ongoing work items" in text
    assert len(text) <= 6000
