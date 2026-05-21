from memorycollector.question_packs import get_question_pack, list_question_packs
from memorycollector.provider_profiles import get_provider_profile, list_provider_profiles


def test_provider_profiles_include_verified_and_scaffold_web_models():
    profiles = {profile.id: profile for profile in list_provider_profiles()}

    assert profiles["chatgpt"].automation_status == "verified"
    assert profiles["gemini"].automation_status == "verified"
    assert profiles["deepseek"].automation_status == "verified"
    assert profiles["claude"].automation_status in {"experimental", "verified"}
    assert profiles["kimi"].automation_status == "scaffold"
    assert profiles["qwen"].automation_status == "scaffold"
    assert profiles["doubao"].automation_status == "scaffold"
    assert profiles["grok"].automation_status == "scaffold"


def test_provider_profile_exposes_workflow_capabilities_and_onboarding_steps():
    gemini = get_provider_profile("gemini")

    assert "source_collect" in gemini.capabilities
    assert "target_inject" in gemini.capabilities
    assert "settings_import" in gemini.capabilities
    assert gemini.settings_import is not None
    assert gemini.settings_import.url == "https://gemini.google.com/import"
    assert any(step.id == "login" for step in gemini.onboarding_steps)
    assert any(step.id == "memory_settings" for step in gemini.onboarding_steps)


def test_claude_profile_uses_streaming_attribute_for_assistant_responses():
    claude = get_provider_profile("claude")

    assert claude.assistant_selectors == ("div[data-is-streaming]",)


def test_generic_question_pack_is_available_for_scaffold_provider():
    pack = get_question_pack("kimi", "full_memory")

    assert pack.provider_id == "kimi"
    assert pack.id == "full_memory"
    assert len(pack.questions) >= 6
    assert any(question.id == "memory_index" for question in pack.questions)

    pack_ids = {pack.provider_id for pack in list_question_packs()}
    assert "kimi" in pack_ids
    assert "grok" in pack_ids