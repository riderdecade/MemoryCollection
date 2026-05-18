from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"


def test_readme_documents_bilingual_setup_and_primary_migrations():
    text = README.read_text(encoding="utf-8")

    required_snippets = [
        "## English Quickstart",
        "## 中文快速开始",
        ".\\skills\\memorycollector-skill\\scripts\\start_debug_chrome.ps1",
        "python -m memorycollector.cli doctor --store data/memory_store.json --raw-dir runtime/agent_runs",
        "--source-provider gemini --target-provider chatgpt --target-provider deepseek",
        "--source-provider chatgpt --target-provider gemini --target-provider deepseek",
        "OpenCLI is optional",
        "OpenCLI 是可选项",
        "USER_ACTION_REQUIRED",
    ]

    for snippet in required_snippets:
        assert snippet in text


def test_readme_documents_privacy_and_future_extension_seams():
    text = README.read_text(encoding="utf-8")

    required_snippets = [
        "## Privacy And Local Data",
        "## 隐私与本地数据",
        "## Future Integrations",
        "## 未来集成接口",
        "Slack",
        "Gmail",
        "LinkedIn",
        "MCP",
        "memory_backends",
        "自研记忆系统",
    ]

    for snippet in required_snippets:
        assert snippet in text
