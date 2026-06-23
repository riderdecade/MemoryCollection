from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_memorycollection_skill_documents_cdp_debug_chrome_workflow():
    skill = ROOT / "skills" / "memorycollection-skill" / "SKILL.md"
    reference = ROOT / "skills" / "memorycollection-skill" / "references" / "cdp-debug-chrome.md"
    launcher = ROOT / "skills" / "memorycollection-skill" / "scripts" / "start_debug_chrome.ps1"

    assert skill.exists()
    assert reference.exists()
    assert launcher.exists()

    skill_text = skill.read_text(encoding="utf-8")
    reference_text = reference.read_text(encoding="utf-8")
    launcher_text = launcher.read_text(encoding="utf-8")

    assert "--remote-debugging-port=9222" in skill_text
    assert "connect_over_cdp" in skill_text
    assert "127.0.0.1:9222/json/version" in reference_text
    assert "Start-Process" in launcher_text
    assert "ArgumentList" in launcher_text
    assert '--user-data-dir=`"$ProfileDir`"' in launcher_text
    assert "debug-chrome-profile" in launcher_text


def test_agent_wrappers_point_to_memorycollection_skill_and_cdp():
    wrapper_paths = [
        ROOT / "CLAUDE.md",
        ROOT / "src" / "memorycollection" / "host" / "codex" / "SKILL.md",
        ROOT / "src" / "memorycollection" / "host" / "claude" / "AGENTS.md",
        ROOT / ".github" / "copilot-instructions.md",
        ROOT / ".github" / "prompts" / "migrate-memory.prompt.md",
    ]

    for path in wrapper_paths:
        text = path.read_text(encoding="utf-8")
        assert "MemoryCollectionSkill" in text
        assert "--remote-debugging-port=9222" in text
        assert "connect_over_cdp" in text
        assert "cdp-status" in text
        assert "cdp-open" in text
        assert "cdp-collect" in text
        assert "cdp-inject" in text


def test_skill_documents_explicit_user_intervention_prompts():
    paths = [
        ROOT / "CLAUDE.md",
        ROOT / "skills" / "memorycollection-skill" / "SKILL.md",
        ROOT / "skills" / "memorycollection-skill" / "references" / "cdp-debug-chrome.md",
        ROOT / "src" / "memorycollection" / "host" / "codex" / "SKILL.md",
        ROOT / "src" / "memorycollection" / "host" / "claude" / "AGENTS.md",
        ROOT / ".github" / "copilot-instructions.md",
        ROOT / ".github" / "prompts" / "migrate-memory.prompt.md",
    ]

    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert "USER_ACTION_REQUIRED" in text
        assert "what the user must do" in text
        assert "how to continue" in text


def test_skill_documents_fresh_complete_migration_guardrails():
    # Core migration guardrails are documented in AGENTS.md and skills/SKILL.md.
    # README is intentionally a terse quick-start; it does not repeat every guardrail.
    paths = [
        ROOT / "AGENTS.md",
        ROOT / "skills" / "memorycollection-skill" / "SKILL.md",
    ]

    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert "complete extraction" in text
        assert "newly printed snapshot_id" in text
        assert "prompt metadata" in text
        assert "python -m memorycollection.cli snapshots" in text


def test_skill_documents_cdp_first_fresh_migration():
    # CDP-first migration contract lives in AGENTS.md and skills/SKILL.md.
    # README has CDP and migrate-fresh in Quick Start but delegates full
    # guardrails to the runtime skill doc.
    paths = [
        ROOT / "AGENTS.md",
        ROOT / "skills" / "memorycollection-skill" / "SKILL.md",
    ]

    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert "CDP-first" in text
        assert "pipeline_log" in text
        assert "migrate-fresh" in text
        assert "UTF-8" in text
        assert "new chat" in text
        assert "save durable memory" in text

    # README must at minimum reference the CDP migration workflow
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CDP" in readme
    assert "migrate-fresh" in readme


def test_readmes_document_fresh_setup_contract():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    readme_zh = (ROOT / "README.zh-CN.md").read_text(encoding="utf-8")

    # Section headers
    assert "## Quick Start" in readme
    assert "## 快速开始" in readme_zh

    # Install commands in both READMEs
    assert "install.ps1" in readme
    assert "install.sh" in readme
    assert "install.ps1" in readme_zh
    assert "install.sh" in readme_zh

    # Doctor and migration commands
    assert "python -m memorycollection.cli doctor" in readme
    assert "python -m memorycollection.cli doctor" in readme_zh

    # CDP browser startup
    assert "start_debug_chrome" in readme
    assert "start_debug_chrome" in readme_zh

    # Memory store references
    assert "data/memory_store.json" in readme
    assert "data/memory_store.json" in readme_zh


def test_agent_guides_point_to_linked_app_setup_guides():
    paths = [
        ROOT / "AGENTS.md",
        ROOT / "skills" / "memorycollection-skill" / "SKILL.md",
    ]

    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert "linked_apps/github.md" in text
        assert "linked_apps/notion.md" in text
        assert "must not ask the user to paste secrets into chat" in text


def test_linked_app_guide_index_and_templates_exist():
    for path in [
        ROOT / "linked_apps" / "README.md",
        ROOT / "linked_apps" / "README.zh-CN.md",
        ROOT / "linked_apps" / "_template.md",
        ROOT / "linked_apps" / "_template.zh-CN.md",
    ]:
        assert path.exists(), str(path)
