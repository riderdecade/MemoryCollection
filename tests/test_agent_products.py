from memorycollection.agent_surface.capabilities import build_capability_payload, render_capabilities_text
from memorycollection.agent_surface.products import list_agent_product_profiles


REQUIRED_PROFILE_FIELDS = {
    "id",
    "name",
    "status",
    "family",
    "aliases",
    "mounting_mode",
    "invocation_surfaces",
    "supported_entrypoints",
    "bootstrap_steps",
    "workflow_hints",
    "notes",
}


def test_agent_product_profiles_expose_generic_mounting_contract():
    payload = build_capability_payload()
    products = {product["id"]: product for product in payload["agent_products"]}

    assert {"codex", "cursor", "claude_code", "github_copilot", "workbuddy", "domestic_workspace_agent"}.issubset(products)
    for product in products.values():
        assert REQUIRED_PROFILE_FIELDS.issubset(product)
        assert "capabilities" in product["supported_entrypoints"]
        assert product["bootstrap_steps"][0].startswith("Run `python -m memorycollection.cli capabilities")
        assert any("onboarding" in step or "agent-task" in step for step in product["bootstrap_steps"])
        assert any("USER_ACTION_REQUIRED" in hint for hint in product["workflow_hints"])
        assert any("unused" in hint.lower() or "不需要" in hint for hint in product["workflow_hints"])


def test_workbuddy_and_domestic_agent_profiles_are_adapter_ready():
    products = {profile.id: profile.as_dict() for profile in list_agent_product_profiles()}

    workbuddy = products["workbuddy"]
    domestic = products["domestic_workspace_agent"]
    assert workbuddy["family"] == "domestic_workspace_agent"
    assert "workbuddy" in workbuddy["aliases"]
    assert "cn_agent_shell" in domestic["aliases"]
    assert workbuddy["mounting_mode"] == "repo_cli_workspace"
    assert domestic["mounting_mode"] == "repo_cli_workspace"
    assert "collect-integration" in workbuddy["supported_entrypoints"]
    assert "migrate-fresh" in domestic["supported_entrypoints"]


def test_capabilities_text_names_agent_bootstrap_contract():
    text = render_capabilities_text()

    assert "workbuddy" in text
    assert "domestic_workspace_agent" in text
    assert "bootstrap" in text.lower()
    assert "python -m memorycollection.cli capabilities --json" in text