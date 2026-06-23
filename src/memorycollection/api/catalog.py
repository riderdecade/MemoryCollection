from __future__ import annotations

from fastapi import FastAPI

from memorycollection.connectors.registry import list_providers
from memorycollection.question_packs import list_question_packs


def register_catalog_routes(app: FastAPI) -> None:
    @app.get("/api/health")
    def health() -> dict[str, bool | str]:
        return {"ok": True, "name": "MemoryCollection"}

    @app.get("/api/providers")
    def providers() -> dict[str, list[dict]]:
        return {"providers": [provider.model_dump(mode="json") for provider in list_providers()]}

    @app.get("/api/question-packs")
    def question_packs() -> dict[str, list[dict]]:
        return {"question_packs": [pack.model_dump(mode="json") for pack in list_question_packs()]}
