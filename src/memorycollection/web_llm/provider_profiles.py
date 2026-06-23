from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal


AutomationStatus = Literal["verified", "experimental", "scaffold", "manual"]


DEFAULT_INPUT_SELECTORS = (
    "textarea",
    "div.ProseMirror",
    "[contenteditable='true']",
    "[role='textbox']",
    "div[contenteditable='true']",
)

DEFAULT_SEND_SELECTORS = (
    "button[data-testid='send-button']",
    "button[aria-label='Send prompt']",
    "button[aria-label='Send message']",
    "button:has-text('Send')",
    "button:has-text('发送')",
)

DEFAULT_ASSISTANT_SELECTORS = (
    "[data-message-author-role='assistant']",
    "message-content",
    ".ds-markdown",
    "div[class*='markdown']",
    "[data-testid='chat-message']",
    "article",
)


@dataclass(frozen=True)
class ProviderOnboardingStep:
    id: str
    title: str
    detail: str
    user_action: bool = True

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "title": self.title,
            "detail": self.detail,
            "user_action": self.user_action,
        }


@dataclass(frozen=True)
class SettingsImportProfile:
    url: str
    textbox_selectors: tuple[str, ...]
    submit_selectors: tuple[str, ...]
    checked_entries: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "url": self.url,
            "textbox_selectors": list(self.textbox_selectors),
            "submit_selectors": list(self.submit_selectors),
            "checked_entries": list(self.checked_entries),
        }


@dataclass(frozen=True)
class SourceSettingsExtractionProfile:
    transport: str
    source: str
    checked_entries: tuple[str, ...]
    url: str = ""
    trigger_selectors: tuple[str, ...] = ()
    entry_container_selectors: tuple[str, ...] = ()
    entry_selectors: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, object]:
        return {
            "transport": self.transport,
            "source": self.source,
            "checked_entries": list(self.checked_entries),
            "url": self.url,
            "trigger_selectors": list(self.trigger_selectors),
            "entry_container_selectors": list(self.entry_container_selectors),
            "entry_selectors": list(self.entry_selectors),
        }


@dataclass(frozen=True)
class ProviderAutomationProfile:
    id: str
    name: str
    start_url: str
    automation_status: AutomationStatus
    provider_family: str = "global_web_llm"
    region: str = "global"
    capabilities: tuple[str, ...] = ("source_collect", "target_inject")
    new_chat_selectors: tuple[str, ...] = ()
    input_selectors: tuple[str, ...] = DEFAULT_INPUT_SELECTORS
    send_selectors: tuple[str, ...] = DEFAULT_SEND_SELECTORS
    assistant_selectors: tuple[str, ...] = DEFAULT_ASSISTANT_SELECTORS
    source_allow_conversation_diff: bool = False
    conversation_diff_trim_after_last_prompt: bool = False
    conversation_diff_drop_prefixes: tuple[str, ...] = ()
    conversation_diff_drop_lines: tuple[str, ...] = ()
    conversation_diff_stop_markers: tuple[str, ...] = ()
    onboarding_steps: tuple[ProviderOnboardingStep, ...] = ()
    settings_import: SettingsImportProfile | None = None
    source_settings_extraction: SourceSettingsExtractionProfile | None = None
    notes: str = ""

    @property
    def supports_web_automation(self) -> bool:
        return self.automation_status in {"verified", "experimental", "scaffold"}

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "start_url": self.start_url,
            "automation_status": self.automation_status,
            "provider_family": self.provider_family,
            "region": self.region,
            "capabilities": list(self.capabilities),
            "supports_web_automation": self.supports_web_automation,
            "onboarding_steps": [step.as_dict() for step in self.onboarding_steps],
            "settings_import": self.settings_import.as_dict() if self.settings_import else None,
            "source_settings_extraction": (
                self.source_settings_extraction.as_dict() if self.source_settings_extraction else None
            ),
            "notes": self.notes,
        }


def _common_onboarding(provider_name: str) -> tuple[ProviderOnboardingStep, ...]:
    return (
        ProviderOnboardingStep(
            id="login",
            title=f"Log in to {provider_name}",
            detail="Open the provider in the trusted debug Chrome and complete login, MFA, CAPTCHA, account selection, and suspicious-login checks yourself.",
        ),
        ProviderOnboardingStep(
            id="new_chat",
            title="Make a clean chat input visible",
            detail="MemoryCollection always extracts and injects in a fresh chat. Keep the normal chat input visible before continuing.",
        ),
        ProviderOnboardingStep(
            id="memory_settings",
            title="Check memory or personalization settings",
            detail="Enable memory/personalization if the provider supports it. If not, the migration still works as continuity context.",
        ),
    )


def _profile(
    provider_id: str,
    name: str,
    start_url: str,
    *,
    automation_status: AutomationStatus = "scaffold",
    provider_family: str = "global_web_llm",
    region: str = "global",
    capabilities: tuple[str, ...] = ("source_collect", "target_inject"),
    new_chat_selectors: tuple[str, ...] = (),
    input_selectors: tuple[str, ...] = DEFAULT_INPUT_SELECTORS,
    send_selectors: tuple[str, ...] = DEFAULT_SEND_SELECTORS,
    assistant_selectors: tuple[str, ...] = DEFAULT_ASSISTANT_SELECTORS,
    source_allow_conversation_diff: bool = False,
    conversation_diff_trim_after_last_prompt: bool = False,
    conversation_diff_drop_prefixes: tuple[str, ...] = (),
    conversation_diff_drop_lines: tuple[str, ...] = (),
    conversation_diff_stop_markers: tuple[str, ...] = (),
    settings_import: SettingsImportProfile | None = None,
    source_settings_extraction: SourceSettingsExtractionProfile | None = None,
    notes: str = "",
) -> ProviderAutomationProfile:
    if settings_import and "settings_import" not in capabilities:
        capabilities = (*capabilities, "settings_import")
    if source_settings_extraction and "source_settings_extract" not in capabilities:
        capabilities = (*capabilities, "source_settings_extract")
    return ProviderAutomationProfile(
        id=provider_id,
        name=name,
        start_url=start_url,
        automation_status=automation_status,
        provider_family=provider_family,
        region=region,
        capabilities=capabilities,
        new_chat_selectors=new_chat_selectors,
        input_selectors=input_selectors,
        send_selectors=send_selectors,
        assistant_selectors=assistant_selectors,
        source_allow_conversation_diff=source_allow_conversation_diff,
        conversation_diff_trim_after_last_prompt=conversation_diff_trim_after_last_prompt,
        conversation_diff_drop_prefixes=conversation_diff_drop_prefixes,
        conversation_diff_drop_lines=conversation_diff_drop_lines,
        conversation_diff_stop_markers=conversation_diff_stop_markers,
        onboarding_steps=_common_onboarding(name),
        settings_import=settings_import,
        source_settings_extraction=source_settings_extraction,
        notes=notes,
    )


CHATGPT_SOURCE_SETTINGS_EXTRACTION = SourceSettingsExtractionProfile(
    transport="cdp",
    source="chatgpt_personalization_manage_memory",
    checked_entries=("Personalization", "Manage memories", "Memory summary"),
    url="https://chatgpt.com/",
    trigger_selectors=(
        "button:has-text('Manage memories')",
        "button[aria-label*='Manage memories']",
        "button:has-text('管理记忆')",
        "button[aria-label*='管理记忆']",
        "button:has-text('管理')",
    ),
    entry_container_selectors=(
        "#modal-golden-hour-memories",
        "[data-testid='modal-golden-hour-memories']",
        "[role='dialog']",
    ),
    entry_selectors=(
        "#modal-golden-hour-memories .whitespace-pre-wrap",
        "[role='dialog'] .whitespace-pre-wrap",
        ".whitespace-pre-wrap",
    ),
)


CHATGPT_SETTINGS_IMPORT = SettingsImportProfile(
    url="https://chatgpt.com/",
    textbox_selectors=(
        "textarea[placeholder*='Add or update']",
        "textarea[aria-label*='correction']",
        "textarea",
    ),
    submit_selectors=(
        "button[aria-label*='Submit']",
        "button:has-text('Submit')",
    ),
    checked_entries=("Personalization", "Manage memories", "Memory summary", "Add or update"),
)


GEMINI_SETTINGS_IMPORT = SettingsImportProfile(
    url="https://gemini.google.com/import",
    textbox_selectors=(
        "textarea[placeholder*='Paste']",
        "textarea.paste-textarea",
        "textarea",
        "[contenteditable='true']",
        "[role='textbox']",
    ),
    submit_selectors=(
        "button:has-text('Add memory')",
        "button[aria-label*='Add memory']",
        "button:has-text('Add')",
        "button[aria-label*='Add']",
        "button:has-text('添加')",
    ),
    checked_entries=("Gemini Import memory", "Paste your info here", "Add memory"),
)


DOMESTIC_NEW_CHAT_SELECTORS = (
    "button[aria-label*='新']",
    "button[aria-label*='New']",
    "button:has-text('新对话')",
    "button:has-text('新建对话')",
    "button:has-text('新建会话')",
    "button:has-text('开启新对话')",
    "button:has-text('New chat')",
    "button:has-text('New Chat')",
    "a:has-text('新对话')",
    "a:has-text('New chat')",
)


DOMESTIC_INPUT_SELECTORS = (
    "textarea[placeholder*='问']",
    "textarea[placeholder*='输入']",
    "textarea[placeholder*='发消息']",
    "textarea[placeholder*='message']",
    "div[contenteditable='true']",
    "[contenteditable='true']",
    "div.ProseMirror",
    "[role='textbox']",
    "textarea",
)


DOMESTIC_SEND_SELECTORS = (
    "button[aria-label*='发送']",
    "button[aria-label*='Send']",
    "button:has-text('发送')",
    "button:has-text('Send')",
    "button[data-testid='send-button']",
    "button[type='submit']",
)


DOMESTIC_ASSISTANT_SELECTORS = (
    ".ds-markdown",
    ".markdown-body",
    "div[class*='markdown']",
    "div[class*='Markdown']",
    "div[class*='answer']",
    "div[class*='assistant']",
    "div[class*='message-content']",
    "[data-testid='chat-message']",
    "[data-testid='message-content']",
    "article",
)


def _domestic_profile(
    provider_id: str,
    name: str,
    start_url: str,
    *,
    automation_status: AutomationStatus = "experimental",
    new_chat_selectors: tuple[str, ...] = DOMESTIC_NEW_CHAT_SELECTORS,
    assistant_selectors: tuple[str, ...] = DOMESTIC_ASSISTANT_SELECTORS,
    source_allow_conversation_diff: bool = False,
    conversation_diff_trim_after_last_prompt: bool = False,
    conversation_diff_drop_prefixes: tuple[str, ...] = (),
    conversation_diff_drop_lines: tuple[str, ...] = (),
    conversation_diff_stop_markers: tuple[str, ...] = (),
    notes: str,
) -> ProviderAutomationProfile:
    return _profile(
        provider_id,
        name,
        start_url,
        automation_status=automation_status,
        provider_family="domestic_web_llm",
        region="cn",
        new_chat_selectors=new_chat_selectors,
        input_selectors=DOMESTIC_INPUT_SELECTORS,
        send_selectors=DOMESTIC_SEND_SELECTORS,
        assistant_selectors=assistant_selectors,
        source_allow_conversation_diff=source_allow_conversation_diff,
        conversation_diff_trim_after_last_prompt=conversation_diff_trim_after_last_prompt,
        conversation_diff_drop_prefixes=conversation_diff_drop_prefixes,
        conversation_diff_drop_lines=conversation_diff_drop_lines,
        conversation_diff_stop_markers=conversation_diff_stop_markers,
        notes=notes,
    )


PROVIDER_PROFILES: dict[str, ProviderAutomationProfile] = {
    "chatgpt": _profile(
        "chatgpt",
        "ChatGPT",
        "https://chatgpt.com/",
        automation_status="verified",
        new_chat_selectors=(
            "a[href='/']",
            "a[aria-label='New chat']",
            "button[aria-label='New chat']",
            "text=New chat",
        ),
        settings_import=CHATGPT_SETTINGS_IMPORT,
        source_settings_extraction=CHATGPT_SOURCE_SETTINGS_EXTRACTION,
        assistant_selectors=(
            "[data-message-author-role='assistant']",
            "[data-testid^='conversation-turn-']:has([data-message-author-role='assistant'])",
        ),
        notes="Verified in the CDP-first migration path.",
    ),
    "gemini": _profile(
        "gemini",
        "Gemini",
        "https://gemini.google.com/app",
        automation_status="verified",
        new_chat_selectors=(
            "button[aria-label='New Chat']",
            "button[aria-label='New chat']",
            "side-nav-action-button[data-test-id='new-chat-button']",
            "text=New chat",
        ),
        assistant_selectors=("message-content", "div.model-response-text"),
        settings_import=GEMINI_SETTINGS_IMPORT,
        notes="Verified for chat-based extraction/injection; settings import is CDP-first and nonfatal.",
    ),
    "deepseek": _domestic_profile(
        "deepseek",
        "DeepSeek",
        "https://chat.deepseek.com/",
        automation_status="verified",
        new_chat_selectors=(
            "button:has-text('New chat')",
            "button:has-text('新对话')",
            "a:has-text('New chat')",
            "a:has-text('新对话')",
        ),
        assistant_selectors=(".ds-markdown", "div[class*='markdown']", "article"),
        notes="Verified in the CDP-first migration path.",
    ),
    "claude": _profile(
        "claude",
        "Claude",
        "https://claude.ai/new",
        automation_status="experimental",
        new_chat_selectors=(
            "a[href='/new']",
            "button[aria-label='New chat']",
            "button[aria-label='Start new chat']",
            "text=New chat",
        ),
        input_selectors=(
            "div.ProseMirror",
            "[contenteditable='true']",
            "div[contenteditable='true']",
            "[role='textbox']",
            "textarea",
        ),
        assistant_selectors=(
            "div[data-is-streaming]",
            "div[data-message-author-role='assistant']",
            "div[class*='assistant']",
            "div[class*='message-content']",
            "article",
        ),
        source_allow_conversation_diff=False,
        notes="Experimental; Claude uses ProseMirror contenteditable input + streaming assistant. Validate DOM selectors with real CDP session before marking verified.",
    ),
    "grok": _profile(
        "grok",
        "Grok",
        "https://grok.com/",
        automation_status="verified",
        new_chat_selectors=(
            "a[href='/']",
            "button[aria-label='New chat']",
            "button[aria-label='New Chat']",
            "button:has-text('New chat')",
            "button:has-text('New Chat')",
        ),
        input_selectors=(
            "div.ProseMirror",
            "[contenteditable='true']",
            "div[contenteditable='true']",
            "[role='textbox']",
            "textarea",
        ),
        send_selectors=(
            "button[type='submit']",
            "button[aria-label='Send message']",
            "button[aria-label='Send prompt']",
            "button:has-text('Send')",
            *DEFAULT_SEND_SELECTORS,
        ),
        assistant_selectors=(
            "div[class*='message']",
            "div[class*='assistant']",
            "div[class*='markdown']",
            "[data-testid='chat-message']",
            "article",
        ),
        notes="Verified with real CDP injection on 2026-06-02. Grok uses ProseMirror contenteditable div (no textarea). Send button is button[type='submit'].",
    ),
    "mistral": _profile("mistral", "Mistral", "https://chat.mistral.ai/chat", notes="Scaffold profile; validate DOM selectors before production use."),
    "copilot": _profile("copilot", "Microsoft Copilot", "https://copilot.microsoft.com/", notes="Scaffold profile; validate DOM selectors before production use."),
    "kimi": _domestic_profile(
        "kimi",
        "Kimi",
        "https://www.kimi.com/chat/",
        automation_status="verified",
        new_chat_selectors=(
            "a[href='/chat/']",
            "a[href='/']",
            "button:has-text('新建会话')",
            "button:has-text('新对话')",
            "button:has-text('New chat')",
            *DOMESTIC_NEW_CHAT_SELECTORS,
        ),
        notes="Verified in real CDP-first migrations as both source and target on 2026-05-27.",
    ),
    "qwen": _domestic_profile(
        "qwen",
        "Qwen",
        "https://chat.qwen.ai/",
        new_chat_selectors=(
            "a[href='/']",
            "button:has-text('New Chat')",
            "button:has-text('New chat')",
            "button:has-text('新对话')",
            *DOMESTIC_NEW_CHAT_SELECTORS,
        ),
        notes="Experimental domestic web profile. Covered by selector contract tests; run a real CDP migration before marking verified.",
    ),
    "doubao": _domestic_profile(
        "doubao",
        "Doubao",
        "https://www.doubao.com/chat/",
        automation_status="verified",
        new_chat_selectors=(
            "a[href='/chat/']",
            "button:has-text('新对话')",
            "button:has-text('开启新对话')",
            "button:has-text('New chat')",
            *DOMESTIC_NEW_CHAT_SELECTORS,
        ),
        source_allow_conversation_diff=True,
        conversation_diff_trim_after_last_prompt=True,
        conversation_diff_drop_prefixes=("回复",),
        conversation_diff_drop_lines=("内容由豆包 AI 生成，请仔细甄别", "下载电脑版"),
        conversation_diff_stop_markers=("快速", "超能模式", "Beta", "PPT 生成", "AI 表格", "图像生成", "更多"),
        notes="Verified in real CDP-first migrations as both source and target on 2026-05-27; source collection uses profile-driven conversation-diff cleanup.",
    ),
    "perplexity": _profile("perplexity", "Perplexity", "https://www.perplexity.ai/", notes="Scaffold profile; validate DOM selectors before production use."),
    "poe": _profile("poe", "Poe", "https://poe.com/", notes="Scaffold profile; validate DOM selectors before production use."),
    "yuanbao": _domestic_profile(
        "yuanbao",
        "Yuanbao",
        "https://yuanbao.tencent.com/chat",
        new_chat_selectors=(
            "a[href='/chat']",
            "button:has-text('新建对话')",
            "button:has-text('新对话')",
            "button:has-text('New chat')",
            *DOMESTIC_NEW_CHAT_SELECTORS,
        ),
        notes="Experimental domestic web profile. Covered by selector contract tests; run a real CDP migration before marking verified.",
    ),
    "other": ProviderAutomationProfile(
        id="other",
        name="Other Web LLM",
        start_url="https://www.google.com/",
        automation_status="manual",
        capabilities=("manual_capture", "manual_inject"),
        onboarding_steps=_common_onboarding("the provider"),
        notes="Manual fallback profile for unsupported providers.",
    ),
}


def list_provider_profiles() -> list[ProviderAutomationProfile]:
    return list(PROVIDER_PROFILES.values())


def get_provider_profile(provider_id: str) -> ProviderAutomationProfile:
    try:
        return PROVIDER_PROFILES[provider_id]
    except KeyError:
        base = PROVIDER_PROFILES["other"]
        return replace(
            base,
            id=provider_id,
            name=provider_id.replace("_", " ").title(),
            automation_status="manual",
            notes="Unregistered provider. Use manual capture or add a provider profile.",
        )


PROVIDER_URLS = {profile.id: profile.start_url for profile in list_provider_profiles()}
NEW_CHAT_SELECTORS = {profile.id: list(profile.new_chat_selectors) for profile in list_provider_profiles()}
ASSISTANT_SELECTORS = {profile.id: list(profile.assistant_selectors) for profile in list_provider_profiles()}
