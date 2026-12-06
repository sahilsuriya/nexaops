from tests.conftest import make_org


def test_admin_can_discover_and_allowlist_tenant_mcp_tools(client, monkeypatch):
    org = make_org(client)
    created = org.post(
        "/integrations/mcp",
        {"name": "Stock server", "endpoint": "https://mcp.example.test/mcp", "secret_ref": "STOCK_MCP_TOKEN"},
    )
    assert created.status_code == 201
    connector_id = created.json()["data"]["id"]
    assert created.json()["data"]["enabled"] is False

    monkeypatch.setattr(
        "app.api.v1.integrations.discover_mcp_tools",
        lambda endpoint, secret_ref: [{"name": "get_stock", "description": "Read stock.", "input_schema": {"type": "object"}}],
    )
    discovered = org.post(f"/integrations/mcp/{connector_id}/discover")
    assert discovered.status_code == 200
    assert discovered.json()["data"]["available_tools"][0]["name"] == "get_stock"

    configured = org.put(f"/integrations/mcp/{connector_id}", {"allowed_tools": ["get_stock"], "enabled": True})
    assert configured.status_code == 200 and configured.json()["data"]["enabled"] is True
    assert configured.json()["data"]["secret_ref"] == "STOCK_MCP_TOKEN"

    other = make_org(client)
    assert other.get("/integrations/mcp").json()["data"] == []
    assert other.put(f"/integrations/mcp/{connector_id}", {"allowed_tools": ["get_stock"], "enabled": True}).status_code == 404


def test_mcp_connector_rejects_unapproved_hosts(client):
    org = make_org(client)
    response = org.post(
        "/integrations/mcp",
        {"name": "Unapproved", "endpoint": "https://not-allowed.example.test/mcp"},
    )
    assert response.status_code == 422
