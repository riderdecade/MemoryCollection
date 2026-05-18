from __future__ import annotations

from memorycollector.connectors.manual import ManualPasteConnector
from memorycollector.models import DEFAULT_MEMORY_QUESTION, ProviderInfo, ProviderId


MEMORY_QUESTION = DEFAULT_MEMORY_QUESTION


PROVIDERS: dict[ProviderId, ProviderInfo] = {
    "chatgpt": ProviderInfo(
        id="chatgpt",
        name="ChatGPT",
        memory_question=MEMORY_QUESTION,
        connector_id="manual_paste",
        supports_web_automation=True,
    ),
    "gemini": ProviderInfo(
        id="gemini",
        name="Gemini",
        memory_question=MEMORY_QUESTION,
        connector_id="manual_paste",
        supports_web_automation=True,
    ),
    "claude": ProviderInfo(
        id="claude",
        name="Claude",
        memory_question=MEMORY_QUESTION,
        connector_id="manual_paste",
        supports_web_automation=True,
    ),
    "deepseek": ProviderInfo(
        id="deepseek",
        name="DeepSeek",
        memory_question=MEMORY_QUESTION,
        connector_id="manual_paste",
        supports_web_automation=True,
    ),
    "other": ProviderInfo(
        id="other",
        name="Other",
        memory_question=MEMORY_QUESTION,
        connector_id="manual_paste",
        supports_web_automation=False,
    ),
}


CONNECTORS = {
    "manual_paste": ManualPasteConnector(),
}


def list_providers() -> list[ProviderInfo]:
    return list(PROVIDERS.values())


def get_provider(provider_id: ProviderId) -> ProviderInfo:
    return PROVIDERS[provider_id]


def get_connector(connector_id: str = "manual_paste") -> ManualPasteConnector:
    return CONNECTORS[connector_id]
