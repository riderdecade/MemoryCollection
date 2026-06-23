from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
README_ZH = ROOT / "README.zh-CN.md"


def test_readme_documents_english_setup_and_primary_migrations():
    text = README.read_text(encoding="utf-8")

    required_snippets = [
        # Header and language link
        "README.zh-CN.md",
        # Quick Start
        "## Quick Start",
        "install/MC_skill_install.md",
        r".\install.ps1",
        "bash ./install.sh",
        # CDP browser and migration commands in Quick Start
        r".\skills\memorycollection-skill\scripts\start_debug_chrome.ps1",
        "python -m memorycollection.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs",
        "--source-provider chatgpt --target-provider gemini --target-provider deepseek",
        # Usage section
        "## Usage",
        "open the Memory Library frontend",
        "python -m uvicorn memorycollection.app:app",
        # Providers + Grok verified
        "## Supported Providers",
        "collect + inject",
        "Grok",
        "Verified",
        # Architecture
        "## Architecture",
        "web_llm/",
        "connectors/cdp.py",
        "memory_bridge.py",
        # Agent support
        "## Agent Support",
        "WorkBuddy",
        "Hermes, OpenClaw",
        # API
        "/api/integrations",
        "/api/integrations/{connector_id}/collect",
        "/api/migrations",
        # External apps
        "## External Apps",
        "collect-memory --connector notion",
        "collect-memory --connector github",
    ]

    for snippet in required_snippets:
        assert snippet in text, f"Missing: {snippet!r}"


def test_readme_documents_english_privacy_and_extension_points():
    text = README.read_text(encoding="utf-8")

    required_snippets = [
        # Privacy
        "## Privacy",
        "data/",
        "runtime/",
        "local.env",
        # External apps and linked guides
        "## External Apps",
        "linked_apps/notion.md",
        "linked_apps/github.md",
        # Architecture modules
        "integrations/",
        "local_memory/",
        "agent_surface/",
        "automation/",
        "src/memorycollection/web_llm/provider_profiles.py",
        "memory_normalization.py",
        # API surface
        "/api/memory-library/records",
        "PATCH /api/memory-library/records/{memory_id}",
        "DELETE /api/memory-library/records/{memory_id}",
        # Install scripts
        "## Install Scripts",
        "install.ps1",
        "install.sh",
        # Development
        "## Development",
        "python -m pytest",
        "python -m ruff check",
        # License
        "## License",
        "MIT",
    ]

    for snippet in required_snippets:
        assert snippet in text, f"Missing: {snippet!r}"


def test_readme_zh_documents_setup_and_extension_points():
    text = README_ZH.read_text(encoding="utf-8")

    required_snippets = [
        # Header and language link
        "# MemoryCollection",
        "[English](README.md)",
        # Quick Start
        "## 快速开始",
        "install/MC_skill_install.md",
        r".\install.ps1",
        "bash ./install.sh",
        # CDP and migration
        r".\skills\memorycollection-skill\scripts\start_debug_chrome.ps1",
        "python -m memorycollection.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs",
        "--source-provider chatgpt --target-provider gemini --target-provider deepseek",
        # Usage
        "## 使用方式",
        "告诉 Agent 要做什么",
        "打开 Memory Library 前端",
        "python -m uvicorn memorycollection.app:app",
        # Providers
        "## Provider 支持",
        "collect + inject",
        "Grok",
        # External apps
        "## 外部 App",
        "collect-memory --connector notion",
        "collect-memory --connector github",
        "linked_apps/notion.md",
        "linked_apps/github.md",
        # Architecture
        "## 架构",
        "web_llm/",
        "memory_bridge.py",
        # Agent support
        "## Agent 支持",
        "WorkBuddy",
        "Hermes、OpenClaw",
        # API
        "/api/integrations",
        "/api/integrations/{connector_id}/collect",
        # Privacy
        "## 隐私",
        # Development
        "## 开发",
        "python -m pytest",
        # License
        "MIT",
    ]

    for snippet in required_snippets:
        assert snippet in text, f"Missing: {snippet!r}"
