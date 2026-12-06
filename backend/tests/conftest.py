import os
import tempfile
import uuid

_tmp = tempfile.mkdtemp(prefix="nexaops-test-")
os.environ.update(DATABASE_URL=f"sqlite:///{_tmp}/test.db", STORAGE_DIR=f"{_tmp}/storage", SEED_DEMO_ON_STARTUP="false", LLM_PROVIDER="mock",
                  RATE_LIMIT_PER_MINUTE="100000", AUTH_RATE_LIMIT_PER_MINUTE="100000", APP_ENV="development", MCP_ALLOWED_HOSTS="mcp.example.test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


class Org:
    def __init__(self, client, email, token, tenant_id):
        self.c, self.email, self.token, self.tenant_id = client, email, token, tenant_id

    @property
    def h(self):
        return {"Authorization": f"Bearer {self.token}"}

    def get(self, url, **kw):
        return self.c.get(f"/api/v1{url}", headers=self.h, **kw)

    def post(self, url, json=None, **kw):
        return self.c.post(f"/api/v1{url}", headers=self.h, json=json, **kw)

    def put(self, url, json=None):
        return self.c.put(f"/api/v1{url}", headers=self.h, json=json)

    def delete(self, url):
        return self.c.delete(f"/api/v1{url}", headers=self.h)

    def upload(self, workspace, name, content: bytes, ctype="text/plain"):
        r = self.c.post("/api/v1/documents/upload", headers=self.h, data={"workspace": workspace}, files={"file": (name, content, ctype)})
        return r


def make_org(client, name="Org") -> Org:
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "Str0ngPassw0rd", "full_name": "Test Admin", "organisation": f"{name} {uuid.uuid4().hex[:4]}"})
    assert r.status_code == 201, r.text
    d = r.json()["data"]
    return Org(client, email, d["access_token"], d["tenant_id"])


def invite(client, admin: Org, role: str) -> Org:
    email = f"{role}-{uuid.uuid4().hex[:6]}@example.com"
    r = admin.post(f"/tenants/{admin.tenant_id}/members/invite", {"email": email, "role": role})
    assert r.status_code == 201, r.text
    tok = r.json()["data"]["dev_invite_token"]
    r = client.post("/api/v1/auth/accept-invite", json={"token": tok, "password": "Str0ngPassw0rd", "full_name": role.title()})
    assert r.status_code == 201, r.text
    return Org(client, email, r.json()["data"]["access_token"], admin.tenant_id)


@pytest.fixture()
def org(client):
    return make_org(client)


@pytest.fixture()
def wholesale_org(client):
    o = make_org(client, "Wholesale")
    assert o.put("/wholesale/tax-profile", {"legal_name": "Test Wholesale Pvt Ltd", "gstin": "27ABCDE1234F1Z5", "address": "1 Test Market Road, Mumbai", "state_code": "27", "email": "billing@example.test", "phone": "9000000000"}).status_code == 200
    prem = o.post("/wholesale/products", {"sku": "RICE-P", "name": "Premium Basmati Rice (25kg bag)", "purchase_cost": "2100", "selling_price": "2450", "tax_rate": "5", "reorder_threshold": "10"}).json()["data"]
    std = o.post("/wholesale/products", {"sku": "RICE-S", "name": "Standard Basmati Rice (25kg bag)", "purchase_cost": "1700", "selling_price": "1950", "tax_rate": "5"}).json()["data"]
    cust = o.post("/wholesale/customers", {"name": "Rahul General Stores", "credit_days": 30}).json()["data"]
    o.post("/wholesale/customers", {"name": "Rohan Foods"})
    assert o.put(f"/wholesale/customers/{cust['id']}/prices/{prem['id']}", {"price": "2380"}).status_code == 200
    assert o.put(f"/wholesale/customers/{cust['id']}/tax-profile", {"legal_name": "Rahul General Stores", "gstin": "", "state_code": "27"}).status_code == 200
    supplier = o.post("/wholesale/suppliers", {"name": "Test Rice Supplier", "email": "supplier@example.test"}).json()["data"]
    for product, hsn in ((prem, "10063010"), (std, "10063090")):
        assert o.put(f"/wholesale/products/{product['id']}/details", {"hsn_code": hsn, "supplier_id": supplier["id"]}).status_code == 200
    for p in (prem, std):
        assert o.post("/wholesale/inventory/movements", {"product_id": p["id"], "kind": "opening", "quantity": "100"}).status_code == 201
    o.prem, o.std, o.cust, o.supplier = prem, std, cust, supplier
    return o
