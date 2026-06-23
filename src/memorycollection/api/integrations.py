from __future__ import annotations

from fastapi import FastAPI, HTTPException

from memorycollection.integration_memory import JsonIntegrationMemoryStore
from memorycollection.integrations import DEFAULT_INTEGRATION_REGISTRY
from memorycollection.models import IntegrationCollectRequest


def register_integration_routes(app: FastAPI, integration_memory_store: JsonIntegrationMemoryStore) -> None:
    @app.get("/api/integrations")
    def integrations() -> dict[str, list[dict]]:
        return {"integrations": DEFAULT_INTEGRATION_REGISTRY.list_metadata()}

    @app.post("/api/integrations/{connector_id}/collect")
    def collect_integration(connector_id: str, request: IntegrationCollectRequest) -> dict[str, object]:
        try:
            connector = DEFAULT_INTEGRATION_REGISTRY.get(connector_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail="Integration connector not found") from error
        records = connector.collect(query=request.query)
        saved_count = 0
        if request.save:
            saved_count = len(integration_memory_store.upsert_records(records))
        return {"connector_id": connector_id, "records": [record.as_dict() for record in records], "saved_count": saved_count}
