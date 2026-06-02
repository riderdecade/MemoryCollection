from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


ProviderId = str
CaptureMethod = Literal["manual_paste", "web_automation", "cdp_automation"]

DEFAULT_MEMORY_QUESTION = (
    "请只列出你已经保存/记住的关于我的长期记忆或个性化信息（如果为空就写 EMPTY 并说明你检查过哪些入口）。"
    "不确定的内容请标注为“不确定”，不要推测。"
)


class CaptureRequest(BaseModel):
    source_provider: ProviderId
    raw_text: str
    title: str | None = None
    tags: list[str] = Field(default_factory=list)
    source_question: str = DEFAULT_MEMORY_QUESTION
    capture_method: CaptureMethod = "manual_paste"

    @field_validator("raw_text")
    @classmethod
    def raw_text_must_not_be_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("raw_text must not be blank")
        return value.strip()

    @field_validator("tags", mode="before")
    @classmethod
    def normalize_tags(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            value = [part.strip() for part in value.split(",")]
        return [str(tag).strip() for tag in value if str(tag).strip()]


class MemorySnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    source_provider: ProviderId
    capture_method: CaptureMethod
    title: str
    raw_text: str
    summary: str
    tags: list[str] = Field(default_factory=list)
    created_at: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class TransferRequest(BaseModel):
    target_provider: ProviderId
    snapshot_ids: list[str]

    @field_validator("snapshot_ids")
    @classmethod
    def snapshot_ids_must_not_be_empty(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("snapshot_ids must not be empty")
        return value


class ProviderInfo(BaseModel):
    id: ProviderId
    name: str
    memory_question: str
    connector_id: str
    supports_web_automation: bool = False
    default_question_pack_id: str = "full_memory"
    automation_status: str = "manual"
    provider_family: str = "global_web_llm"
    region: str = "global"
    capabilities: list[str] = Field(default_factory=list)
    start_url: str | None = None
    onboarding_steps: list[dict[str, Any]] = Field(default_factory=list)
    notes: str = ""


class OnboardingChecklistRequest(BaseModel):
    source_provider: ProviderId = "chatgpt"
    target_providers: list[ProviderId] = Field(default_factory=lambda: ["gemini", "deepseek"])
    endpoint: str = "http://127.0.0.1:9222"
    store_path: str = "data/memory_store.json"
    raw_dir: str = "runtime/agent_runs"
    transport: str = "cdp"

    @field_validator("target_providers")
    @classmethod
    def onboarding_targets_must_not_be_empty(cls, value: list[ProviderId]) -> list[ProviderId]:
        if not value:
            raise ValueError("target_providers must not be empty")
        return value


class IntegrationCollectRequest(BaseModel):
    query: str | None = None
    save: bool = True


class IntegrationLinkUpdateRequest(BaseModel):
    token: str

    @field_validator("token")
    @classmethod
    def token_must_not_be_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("token must not be blank")
        return stripped


class MemoryLibraryUpdateRequest(BaseModel):
    title: str | None = None
    text: str | None = None
    summary: str | None = None
    tags: list[str] | None = None

    @field_validator("title", "text", "summary")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("text fields must not be blank")
        return stripped

    @field_validator("tags", mode="before")
    @classmethod
    def normalize_optional_tags(cls, value: Any) -> list[str] | None:
        if value is None:
            return None
        if isinstance(value, str):
            value = [part.strip() for part in value.split(",")]
        return [str(tag).strip() for tag in value if str(tag).strip()]

    @model_validator(mode="after")
    def at_least_one_change(self) -> "MemoryLibraryUpdateRequest":
        if self.title is None and self.text is None and self.summary is None and self.tags is None:
            raise ValueError("at least one memory field must be provided")
        return self


class BrowserOpenRequest(BaseModel):
    provider_id: ProviderId


class AutomationJobRequest(BaseModel):
    provider_id: ProviderId
    question_pack_id: str = "full_memory"


class MigrationRequest(BaseModel):
    source_provider: ProviderId = "deepseek"
    target_providers: list[ProviderId] = Field(default_factory=lambda: ["chatgpt", "gemini"])
    question_pack_id: str = "full_memory"

    @field_validator("target_providers")
    @classmethod
    def target_providers_must_not_be_empty(cls, value: list[ProviderId]) -> list[ProviderId]:
        if not value:
            raise ValueError("target_providers must not be empty")
        return value


class AgentTaskRequest(BaseModel):
    source_provider: ProviderId = "chatgpt"
    target_providers: list[ProviderId] = Field(default_factory=lambda: ["gemini", "deepseek"])
    question_pack_id: str = "full_memory"

    @field_validator("target_providers")
    @classmethod
    def target_providers_must_not_be_empty(cls, value: list[ProviderId]) -> list[ProviderId]:
        if not value:
            raise ValueError("target_providers must not be empty")
        return value

