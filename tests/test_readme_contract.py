from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
README_ZH = ROOT / "README.zh-CN.md"


def test_readme_documents_english_setup_and_primary_migrations():
    text = README.read_text(encoding="utf-8")

    required_snippets = [
        "agent-assisted toolkit",
        "README.zh-CN.md",
        "## Quickstart",
        "## Provider Support",
          "Pure Memory Package",
        "job progress",
        ".\\skills\\memorycollection-skill\\scripts\\start_debug_chrome.ps1",
        "python -m memorycollection.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs",
        "python -m memorycollection.cli onboarding --source-provider chatgpt --target-provider gemini --target-provider deepseek",
        "python -m memorycollection.cli collect-integration --connector github --query memory",
        "--source-provider gemini --target-provider chatgpt --target-provider deepseek",
        "--source-provider chatgpt --target-provider gemini --target-provider deepseek",
        "OpenCLI is optional",
        "USER_ACTION_REQUIRED",
        "src/memorycollection/provider_profiles.py",
    ]

    for snippet in required_snippets:
        assert snippet in text


def test_readme_documents_english_privacy_and_future_extension_points():
    text = README.read_text(encoding="utf-8")

    required_snippets = [
        "## Privacy And Local Data",
        "## Future Integrations",
        "linked_apps/README.md",
        "linked_apps/github.md",
        "linked_apps/notion.md",
        "## Agent Product Support",
        "WorkBuddy",
        "domestic_workspace_agent",
        "ProviderAutomationProfile",
        "AgentProductProfile",
        "IntegrationConnector",
        "close unused tabs or pages opened by the agent",
        "Kimi to ChatGPT, Gemini, DeepSeek, and Doubao",
        "GET /api/integrations",
        "POST /api/integrations/{connector_id}/collect",
        "Slack, LinkedIn, Notion, Google Drive, and Calendar",
        "Slack",
        "Gmail",
        "LinkedIn",
        "MCP",
        "memory_backends",
        "ProviderAutomationProfile",
        "src/memorycollection/memory_normalization.py",
        "src/memorycollection/automation/jobs.py",
    ]

    for snippet in required_snippets:
        assert snippet in text


def test_readme_zh_documents_setup_and_extension_points():
    text = README_ZH.read_text(encoding="utf-8")

    required_snippets = [
        "# MemoryCollection 中文说明",
        "不是聊天记录导出器",
        "OpenCLI 是可选项",
        "Pure Memory Package",
        "job 进度",
        "python -m memorycollection.cli onboarding --source-provider chatgpt --target-provider gemini --target-provider deepseek",
        "python -m memorycollection.cli collect-integration --connector github --query memory",
        "--source-provider gemini --target-provider chatgpt --target-provider deepseek",
        "--source-provider chatgpt --target-provider gemini --target-provider deepseek",
        "USER_ACTION_REQUIRED",
        "## Agent 产品支持",
        "linked_apps/README.zh-CN.md",
        "linked_apps/github.zh-CN.md",
        "linked_apps/notion.zh-CN.md",
        "WorkBuddy",
        "domestic_workspace_agent",
        "AgentProductProfile",
        "IntegrationConnector",
        "关闭 agent 自己打开且不再需要的页面",
        "Kimi 到 ChatGPT、Gemini、DeepSeek 和 Doubao",
        "## 隐私与本地数据",
        "## 未来集成",
        "POST /api/integrations/{connector_id}/collect",
        "Slack、LinkedIn、Notion、Google Drive 和 Calendar",
        "自研记忆系统",
        "src/memorycollection/provider_profiles.py",
          "src/memorycollection/memory_normalization.py",
        "src/memorycollection/automation/jobs.py",
    ]

    for snippet in required_snippets:
        assert snippet in text
