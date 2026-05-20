from __future__ import annotations

from dataclasses import dataclass, field, replace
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
class ProviderAutomationProfile:
    id: str
    name: str
    start_url: str
    automation_status: AutomationStatus
    capabilities: tuple[str, ...] = ("source_collect", "target_inject")
    new_chat_selectors: tuple[str, ...] = ()
    input_selectors: tuple[str, ...] = DEFAULT_INPUT_SELECTORS
    send_selectors: tuple[str, ...] = DEFAULT_SEND_SELECTORS
    assistant_selectors: tuple[str, ...] = DEFAULT_ASSISTANT_SELECTORS
    onboarding_steps: tuple[ProviderOnboardingStep, ...] = ()
    settings_import: SettingsImportProfile | None = None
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
            "capabilities": list(self.capabilities),
            "supports_web_automation": self.supports_web_automation,
            "onboarding_steps": [step.as_dict() for step in self.onboarding_steps],
            "settings_import": self.settings_import.as_dict() if self.settings_import else None,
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
            detail="MemoryCollector always extracts and injects in a fresh chat. Keep the normal chat input visible before continuing.",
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
    capabilities: tuple[str, ...] = ("source_collect", "target_inject"),
    new_chat_selectors: tuple[str, ...] = (),
    assistant_selectors: tuple[str, ...] = DEFAULT_ASSISTANT_SELECTORS,
    settings_import: SettingsImportProfile | None = None,
    notes: str = "",
) -> ProviderAutomationProfile:
    if settings_import and "settings_import" not in capabilities:
        capabilities = (*capabilities, "settings_import")
    return ProviderAutomationProfile(
        id=provider_id,
        name=name,
        start_url=start_url,
        automation_status=automation_status,
        capabilities=capabilities,
        new_chat_selectors=new_chat_selectors,
        assistant_selectors=assistant_selectors,
        onboarding_steps=_common_onboarding(name),
        settings_import=settings_import,
        notes=notes,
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
    "deepseek": _profile(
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
        new_chat_selectors=("a[href='/new']", "button[aria-label='New chat']", "text=New chat"),
        assistant_selectors=("[data-testid='chat-message']", "div[data-is-streaming]", "article"),
        notes="Profile exists for extension work; validate selectors before claiming production support.",
    ),
    "grok": _profile("grok", "Grok", "https://grok.com/", notes="Scaffold profile; validate DOM selectors before production use."),
    "mistral": _profile("mistral", "Mistral", "https://chat.mistral.ai/chat", notes="Scaffold profile; validate DOM selectors before production use."),
    "copilot": _profile("copilot", "Microsoft Copilot", "https://copilot.microsoft.com/", notes="Scaffold profile; validate DOM selectors before production use."),
    "kimi": _profile("kimi", "Kimi", "https://www.kimi.com/", notes="Scaffold profile; validate DOM selectors before production use."),
    "qwen": _profile("qwen", "Qwen", "https://chat.qwen.ai/", notes="Scaffold profile; validate DOM selectors before production use."),
    "doubao": _profile("doubao", "Doubao", "https://www.doubao.com/chat/", notes="Scaffold profile; validate DOM selectors before production use."),
    "perplexity": _profile("perplexity", "Perplexity", "https://www.perplexity.ai/", notes="Scaffold profile; validate DOM selectors before production use."),
    "poe": _profile("poe", "Poe", "https://poe.com/", notes="Scaffold profile; validate DOM selectors before production use."),
    "yuanbao": _profile("yuanbao", "Yuanbao", "https://yuanbao.tencent.com/chat", notes="Scaffold profile; validate DOM selectors before production use."),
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