from memorycollection.question_packs import get_question_pack, list_question_packs


def test_question_packs_exist_for_main_providers():
    packs = list_question_packs()

    provider_ids = {pack.provider_id for pack in packs}
    assert {"chatgpt", "gemini", "claude", "deepseek"}.issubset(provider_ids)

    for provider_id in ["chatgpt", "gemini", "claude", "deepseek"]:
        pack = get_question_pack(provider_id)
        assert pack.id == "full_memory"
        assert pack.version == "2026-05-18.memory-extraction-v5"
        assert any(question.id == "memory_index" for question in pack.questions)
        assert any("EMPTY" in question.text for question in pack.questions)


def test_question_pack_questions_are_ordered_and_categorized():
    pack = get_question_pack("chatgpt")

    orders = [question.order for question in pack.questions]
    categories = {question.category for question in pack.questions}

    assert orders == sorted(orders)
    assert "memory_index" in categories
    assert "identity" in categories
    assert "preferences" in categories
    assert "active_work" in categories
    assert "self_check" in categories


def test_question_pack_covers_settings_conflicts_privacy_and_omissions():
    required_categories = {
        "memory_settings",
        "conflicts",
        "privacy_boundaries",
        "omissions",
    }

    for provider_id in ["chatgpt", "claude", "deepseek", "other"]:
        pack = get_question_pack(provider_id)
        categories = {question.category for question in pack.questions}

        assert len(pack.questions) >= 16
        assert required_categories.issubset(categories)
        assert any("settings" in question.text.lower() for question in pack.questions)
        assert any("conflict" in question.text.lower() for question in pack.questions)
        assert any("private" in question.text.lower() or "sensitive" in question.text.lower() for question in pack.questions)


def test_question_pack_keeps_count_but_uses_structured_migration_contract():
    common_pack = get_question_pack("chatgpt")
    gemini_pack = get_question_pack("gemini")

    assert len(common_pack.questions) == 16
    assert len(gemini_pack.questions) == 8

    required_terms = {
        "confirmed_saved_memory",
        "evidence_or_entry_point",
        "recency_or_confidence",
        "migration_action",
    }
    for pack in [common_pack, gemini_pack]:
        combined = "\n".join(question.text for question in pack.questions)
        for term in required_terms:
            assert term in combined
        assert "Do not ask follow-up questions" in combined


def test_question_pack_contract_uses_storage_friendly_non_table_records():
    common_pack = get_question_pack("chatgpt")
    gemini_pack = get_question_pack("gemini")

    assert len(common_pack.questions) == 16
    assert len(gemini_pack.questions) == 8

    required_terms = {
        "Do not use Markdown tables",
        "Do not use HTML tables",
        "Use plain Markdown bullets",
        "one durable fact per bullet",
        "self-contained so it can be stored independently",
    }
    for pack in [common_pack, gemini_pack]:
        combined = "\n".join(question.text for question in pack.questions)
        for term in required_terms:
            assert term in combined


def test_question_pack_text_is_readable_utf8_without_mojibake():
    mojibake_markers = {"\ufffd", "浣犺", "涓€у寲", "妫€", "闂"}

    for pack in list_question_packs():
        for question in pack.questions:
            assert not any(marker in question.text for marker in mojibake_markers)
            assert "saved" in question.text.lower() or "memory" in question.text.lower()
            assert len(question.text.strip()) > 40


def test_gemini_question_pack_is_compact_but_covers_core_surface():
    pack = get_question_pack("gemini")
    categories = {question.category for question in pack.questions}

    assert len(pack.questions) >= 8
    assert {
        "memory_index",
        "self_check",
        "identity_background",
        "preferences_workflow_constraints",
        "projects_tasks_decisions",
        "environment_tools_self_check",
        "memory_settings",
        "conflicts_privacy_omissions",
    }.issubset(categories)
    assert any("Do not infer" in question.text for question in pack.questions)
