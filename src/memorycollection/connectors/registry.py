from __future__ import annotations

from memorycollection.connectors.manual import ManualPasteConnector
from memorycollection.models import DEFAULT_MEMORY_QUESTION, ProviderInfo, ProviderId
from memorycollection.provider_profiles import get_provider_profile, list_provider_profiles


MEMORY_QUESTION = DEFAULT_MEMORY_QUESTION


def _provider_info(provider_id: ProviderId) -> ProviderInfo:
    profile = get_provider_profile(provider_id)
    return ProviderInfo(
        id=profile.id,
        name=profile.name,
        memory_question=MEMORY_QUESTION,
        connector_id="manual_paste",
        supports_web_automation=profile.supports_web_automation,
        default_question_pack_id="full_memory",
        automation_status=profile.automation_status,
        provider_family=profile.provider_family,
        region=profile.region,
        capabilities=list(profile.capabilities),
        start_url=profile.start_url,
        onboarding_steps=[step.as_dict() for step in profile.onboarding_steps],
        notes=profile.notes,
    )


PROVIDERS: dict[ProviderId, ProviderInfo] = {
    profile.id: _provider_info(profile.id) for profile in list_provider_profiles()
}


CONNECTORS = {
    "manual_paste": ManualPasteConnector(),
}


def list_providers() -> list[ProviderInfo]:
    return list(PROVIDERS.values())


def get_provider(provider_id: ProviderId) -> ProviderInfo:
    return PROVIDERS.get(provider_id) or _provider_info(provider_id)


def get_connector(connector_id: str = "manual_paste") -> ManualPasteConnector:
    return CONNECTORS[connector_id]
