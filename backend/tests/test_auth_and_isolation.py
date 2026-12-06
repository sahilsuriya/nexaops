from tests.conftest import invite, make_org


def test_register_login_refresh_logout(client):
    o = make_org(client)
    assert o.get("/auth/me").json()["data"]["role"] == "tenant_admin"
    r = client.post("/api/v1/auth/login", json={"email": o.email, "password": "Str0ngPassw0rd"})
    assert r.status_code == 200
    rt = r.json()["data"]["refresh_token"]
    r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": rt})
    assert r2.status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": rt}).status_code == 401  # rotated
    assert client.post("/api/v1/auth/logout", json={"refresh_token": r2.json()["data"]["refresh_token"]}).status_code == 204


def test_bad_credentials_and_weak_password(client):
    o = make_org(client)
    assert client.post("/api/v1/auth/login", json={"email": o.email, "password": "wrong-password1"}).status_code == 401
    r = client.post("/api/v1/auth/register", json={"email": "x@example.com", "password": "short", "full_name": "X", "organisation": "Org X"})
    assert r.status_code == 422
    assert client.get("/api/v1/documents").status_code == 401


def test_tenant_isolation_across_resources(client):
    a, b = make_org(client, "Alpha"), make_org(client, "Beta")
    doc = a.upload("legal", "a.txt", b"Case No: A/1\nPetitioner: Alpha Co\nOn 05/01/2025 the notice was sent.").json()["data"]
    prod = a.post("/wholesale/products", {"sku": "X", "name": "Alpha Product", "purchase_cost": "1", "selling_price": "2"}).json()["data"]
    rec = a.post("/legal/matters", {"data": {"title": "Alpha matter"}}).json()["data"]
    assert b.get(f"/documents/{doc['id']}").status_code == 404
    assert b.delete(f"/documents/{doc['id']}").status_code == 404
    assert b.get("/documents").json()["meta"]["total"] == 0
    assert b.get("/wholesale/products").json()["meta"]["total"] == 0
    assert b.get(f"/legal/matters/{rec['id']}").status_code == 404
    assert b.put(f"/legal/matters/{rec['id']}", {"title": "hijacked"}).status_code == 404
    assert b.get("/documents/search", params={"q": "notice"}).json()["data"] == []
    assert b.post("/wholesale/inventory/movements", {"product_id": prod["id"], "kind": "opening", "quantity": "5"}).status_code == 404
    assert b.get(f"/tenants/{a.tenant_id}/members").status_code == 404


def test_isolation_of_approvals_and_runs(client, wholesale_org):
    a, b = wholesale_org, make_org(client, "Other")
    r = a.post("/ai/workspaces/wholesale/run", {"workflow": "create_order_draft", "input": {"message": "50 bags of premium basmati rice for Rahul at his saved price"}}).json()["data"]
    assert b.get(f"/approvals/{r['approval_id']}").status_code == 404
    assert b.post(f"/approvals/{r['approval_id']}/approve", {}).status_code == 404
    assert b.get(f"/ai/runs/{r['run_id']}").status_code == 404
    assert b.get("/ai/runs").json()["meta"]["total"] == 0


def test_role_permissions(client, wholesale_org):
    admin = wholesale_org
    operator, reviewer, manager = invite(client, admin, "operator"), invite(client, admin, "reviewer"), invite(client, admin, "manager")
    run = operator.post("/ai/workspaces/wholesale/run", {"workflow": "create_order_draft", "input": {"message": "10 bags of premium basmati rice for Rahul"}}).json()["data"]
    aid = run["approval_id"]
    assert operator.post(f"/approvals/{aid}/approve", {}).status_code == 403  # operators cannot approve
    assert manager.post(f"/approvals/{aid}/approve", {}).status_code == 403
    assert reviewer.post("/ai/workspaces/wholesale/run", {"input": {"message": "10 bags premium basmati for Rahul"}}).status_code == 403
    assert manager.post("/wholesale/products", {"sku": "Z", "name": "Zed", "purchase_cost": "1", "selling_price": "2"}).status_code == 403
    assert operator.get("/audit-logs").status_code == 403
    assert manager.get("/audit-logs").status_code == 200
    assert operator.put("/settings/provider", {"provider": "mock", "model": "m"}).status_code == 403
    assert reviewer.post(f"/approvals/{aid}/approve", {}).status_code == 200


def test_invite_membership_removal_takes_effect(client, org):
    op = invite(client, org, "operator")
    members = org.get(f"/tenants/{org.tenant_id}/members").json()["data"]
    mid = next(m["id"] for m in members if m["email"] == op.email)
    assert org.delete(f"/tenants/{org.tenant_id}/members/{mid}").status_code == 204
    assert op.get("/documents").status_code == 403
