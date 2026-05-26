from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
README_ZH = ROOT / "README.zh-CN.md"


def test_readme_documents_english_setup_and_primary_migrations():
    text = README.read_text(encoding="utf-8")

    required_snippets = [
        "agent-assisted toolkit",
                "agent-mounted CLI",
                "memory-management-only UI",
        "README.zh-CN.md",
        "## Quickstart",
        "## Provider Support",
          "Pure Memory Package",
        "job progress",
        "./skills/memorycollector-skill/scripts/start_debug_chrome.sh",
        ".\\skills\\memorycollector-skill\\scripts\\start_debug_chrome.ps1",
        "python -m memorycollector.cli find-browser",
        "python -m memorycollector.cli check-logins --provider chatgpt --provider gemini --provider deepseek",
        "python -m memorycollector.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs",
        "python -m memorycollector.cli onboarding --source-provider chatgpt --target-provider gemini --target-provider deepseek",
        "python -m memorycollector.cli collect-integration --connector github --query memory",
        "scripts/windows/setup_env.ps1",
        "scripts/unix/setup_env.sh",
        "Static web UI",
        "Agent surface",
        "Memory Library API",
        "docs/agent-capabilities.md",
        "python -m memorycollector.cli capabilities",
        "src/memorycollector/agent_surface/",
        "src/memorycollector/environment/",
        "src/memorycollector/local_memory/",
        "src/memorycollector/web_llm/",
        "--source-provider gemini --target-provider chatgpt --target-provider deepseek",
        "--source-provider chatgpt --target-provider gemini --target-provider deepseek",
        "OpenCLI is optional",
        "USER_ACTION_REQUIRED",
        "src/memorycollector/provider_profiles.py",
    ]

    for snippet in required_snippets:
        assert snippet in text


def test_readme_documents_english_privacy_and_future_extension_points():
    text = README.read_text(encoding="utf-8")

    required_snippets = [
        "## Privacy And Local Data",
        "## Future Integrations",
        "GET /api/integrations",
        "POST /api/integrations/{connector_id}/collect",
        "Slack, LinkedIn, Notion, Google Drive, and Calendar",
        "Slack",
        "Gmail",
        "LinkedIn",
        "MCP",
        "memory_backends",
        "ProviderAutomationProfile",
        "src/memorycollector/memory_normalization.py",
        "src/memorycollector/automation/jobs.py",
    ]

    for snippet in required_snippets:
        assert snippet in text


def test_readme_zh_documents_setup_and_extension_points():
    text = README_ZH.read_text(encoding="utf-8")

    required_snippets = [
        "# MemoryCollector 中文说明",
        "agent 挂载的 CLI",
        "只做记忆管理的 UI",
        "不是聊天记录导出器",
        "OpenCLI 是可选项",
        "Pure Memory Package",
        "job 进度",
        "./skills/memorycollector-skill/scripts/start_debug_chrome.sh",
        "python -m memorycollector.cli find-browser",
        "python -m memorycollector.cli check-logins --provider chatgpt --provider gemini --provider deepseek",
        "python -m memorycollector.cli onboarding --source-provider chatgpt --target-provider gemini --target-provider deepseek",
        "python -m memorycollector.cli collect-integration --connector github --query memory",
        "scripts/windows/setup_env.ps1",
        "scripts/unix/setup_env.sh",
        "静态网页 UI",
        "Agent 入口",
        "Memory Library API",
        "docs/agent-capabilities.md",
        "python -m memorycollector.cli capabilities",
        "src/memorycollector/agent_surface/",
        "src/memorycollector/environment/",
        "src/memorycollector/local_memory/",
        "src/memorycollector/web_llm/",
        "--source-provider gemini --target-provider chatgpt --target-provider deepseek",
        "--source-provider chatgpt --target-provider gemini --target-provider deepseek",
        "USER_ACTION_REQUIRED",
        "## 隐私与本地数据",
        "## 未来集成",
        "POST /api/integrations/{connector_id}/collect",
        "Slack、LinkedIn、Notion、Google Drive 和 Calendar",
        "自研记忆系统",
        "src/memorycollector/provider_profiles.py",
          "src/memorycollector/memory_normalization.py",
        "src/memorycollector/automation/jobs.py",
    ]

    for snippet in required_snippets:
        assert snippet in text
