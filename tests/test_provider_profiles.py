from memorycollection.question_packs import get_question_pack, list_question_packs
from memorycollection.provider_profiles import get_provider_profile, list_provider_profiles


DOMESTIC_WEB_MODEL_IDS = ("deepseek", "kimi", "doubao", "qwen", "yuanbao")


def test_provider_profiles_include_verified_and_scaffold_web_models():
    profiles = {profile.id: profile for profile in list_provider_profiles()}

    assert profiles["chatgpt"].automation_status == "verified"
    assert profiles["gemini"].automation_status == "verified"
    assert profiles["deepseek"].automation_status == "verified"
    assert profiles["claude"].automation_status in {"experimental", "verified"}
    assert profiles["kimi"].automation_status == "verified"
    assert profiles["qwen"].automation_status == "experimental"
    assert profiles["doubao"].automation_status == "verified"
    assert profiles["grok"].automation_status == "verified"


def test_domestic_web_models_are_bidirectional_migration_profiles():
    profiles = {profile.id: profile for profile in list_provider_profiles()}

    for provider_id in DOMESTIC_WEB_MODEL_IDS:
        profile = profiles[provider_id]
        assert profile.provider_family == "domestic_web_llm"
        assert profile.region == "cn"
        assert profile.automation_status in {"verified", "experimental"}
        assert "source_collect" in profile.capabilities
        assert "target_inject" in profile.capabilities
        assert profile.new_chat_selectors
        assert profile.input_selectors
        assert profile.send_selectors
        assert profile.assistant_selectors


def test_provider_profile_exposes_workflow_capabilities_and_onboarding_steps():
    chatgpt = get_provider_profile("chatgpt")
    gemini = get_provider_profile("gemini")

    assert "settings_import" in chatgpt.capabilities
    assert "source_settings_extract" in chatgpt.capabilities
    assert chatgpt.settings_import is not None
    assert chatgpt.settings_import.url == "https://chatgpt.com/"
    assert chatgpt.source_settings_extraction is not None
    assert chatgpt.source_settings_extraction.url == "https://chatgpt.com/"
    assert "source_collect" in gemini.capabilities
    assert "target_inject" in gemini.capabilities
    assert "settings_import" in gemini.capabilities
    assert gemini.settings_import is not None
    assert gemini.settings_import.url == "https://gemini.google.com/import"
    assert any(step.id == "login" for step in gemini.onboarding_steps)
    assert any(step.id == "memory_settings" for step in gemini.onboarding_steps)


def test_claude_profile_uses_streaming_attribute_for_assistant_responses():
    claude = get_provider_profile("claude")

    # Claude uses ProseMirror contenteditable input; assistant detection
    # starts with the streaming marker and falls back to generic patterns.
    assert "div[data-is-streaming]" in claude.assistant_selectors
    assert "div.ProseMirror" in claude.input_selectors
    assert claude.automation_status == "experimental"


def test_grok_profile_upgraded_from_scaffold_with_proper_selectors():
    grok = get_provider_profile("grok")

    assert grok.automation_status == "verified"
    assert grok.start_url == "https://grok.com/"
    # Grok now uses ProseMirror contenteditable div (not textarea)
    assert "div.ProseMirror" in grok.input_selectors
    assert "[contenteditable='true']" in grok.input_selectors
    # Send button
    assert grok.send_selectors
    assert any("submit" in s for s in grok.send_selectors)
    # New chat selectors
    assert grok.new_chat_selectors
    assert any("new" in s.lower() for s in grok.new_chat_selectors)
    # Question pack auto-generated
    pack = get_question_pack("grok", "full_memory")
    assert pack.provider_id == "grok"
    assert len(pack.questions) >= 6


def test_generic_question_pack_is_available_for_scaffold_provider():
    pack = get_question_pack("kimi", "full_memory")

    assert pack.provider_id == "kimi"
    assert pack.id == "full_memory"
    assert len(pack.questions) >= 6
    assert any(question.id == "memory_index" for question in pack.questions)

    pack_ids = {pack.provider_id for pack in list_question_packs()}
    assert "kimi" in pack_ids
    assert "grok" in pack_ids


def test_each_domestic_web_model_has_question_pack_for_source_collection():
    for provider_id in DOMESTIC_WEB_MODEL_IDS:
        pack = get_question_pack(provider_id, "full_memory")
        assert pack.provider_id == provider_id
        assert [question.id for question in pack.questions[:2]] == ["memory_index", "settings_self_check"]
