from decimal import Decimal

from app.domains.wholesale.service import compute_lines, match_candidates


def _run(o, msg):
    return o.post("/ai/workspaces/wholesale/run", {"workflow": "create_order_draft", "input": {"message": msg}}).json()["data"]


def stock(o, pid):
    return Decimal(next(s["on_hand"] for s in o.get("/wholesale/inventory").json()["data"] if s["product_id"] == pid))


def test_basmati_scenario_end_to_end(wholesale_org):
    o = wholesale_org
    res = _run(o, "Prepare a draft order for 50 bags of premium basmati rice for Rahul at his saved price.")
    assert res["status"] == "draft_created" and res["is_demo_generated"] is True
    assert "Demo output" in res["summary"] and res["notice"].startswith("AI-generated")
    assert res["draft"]["lines"][0]["unit_price"] == "2380.00"  # customer saved price, not list price 2450
    assert res["draft"]["total"] == "124950.00"  # 50*2380 + 5% tax, computed by code
    assert {e["type"] for e in res["evidence"]} == {"price", "stock"}
    order = o.get(f"/wholesale/orders/{res['order_id']}").json()["data"]
    assert order["status"] == "draft"
    assert stock(o, o.prem["id"]) == 100  # no stock movement before approval
    appr = o.get(f"/approvals/{res['approval_id']}").json()["data"]
    assert appr["status"] == "pending" and appr["is_demo_generated"]
    assert o.post(f"/approvals/{appr['id']}/approve", {"comment": "ok"}).status_code == 200
    assert o.get(f"/wholesale/orders/{res['order_id']}").json()["data"]["status"] == "confirmed"
    assert stock(o, o.prem["id"]) == 50
    assert o.post(f"/approvals/{appr['id']}/approve", {}).status_code == 409  # cannot decide twice
    run = o.get(f"/ai/runs/{res['run_id']}").json()["data"]
    assert run["is_mock"] and run["status"] == "succeeded" and run["output"]["steps"]


def test_rejected_draft_never_changes_stock(wholesale_org):
    o = wholesale_org
    res = _run(o, "20 bags of premium basmati rice for Rahul")
    assert o.post(f"/approvals/{res['approval_id']}/reject", {}).status_code == 422  # comment required
    assert o.post(f"/approvals/{res['approval_id']}/reject", {"comment": "wrong qty"}).status_code == 200
    assert o.get(f"/wholesale/orders/{res['order_id']}").json()["data"]["status"] == "draft"
    assert stock(o, o.prem["id"]) == 100


def test_ambiguity_asks_questions_and_creates_no_order(wholesale_org):
    o = wholesale_org
    before = o.get("/wholesale/orders").json()["meta"]["total"]
    res = _run(o, "50 bags of basmati rice for Rahul")
    assert res["status"] == "needs_clarification" and any("several products" in q for q in res["questions"])
    res = _run(o, "50 bags of premium basmati rice for Nobody")
    assert res["status"] == "needs_clarification"
    assert o.get("/wholesale/orders").json()["meta"]["total"] == before


def test_stock_shortfall_is_flagged_and_invoice_needs_approval(wholesale_org):
    o = wholesale_org
    res = _run(o, "500 bags of premium basmati rice for Rahul")
    assert any("shortfall" in q for q in res["questions"])
    ok = _run(o, "5 bags of premium basmati rice for Rahul")
    o.post(f"/approvals/{ok['approval_id']}/approve", {})
    draft_invoices = o.get("/wholesale/invoices").json()["data"]
    assert len(draft_invoices) == 1 and draft_invoices[0]["status"] == "draft"
    inv = o.post(f"/wholesale/orders/{ok['order_id']}/invoice-request").json()["data"]
    assert inv["status"] == "pending"
    o.post(f"/approvals/{inv['approval_id']}/approve", {})
    invoices = o.get("/wholesale/invoices").json()["data"]
    assert len(invoices) == 1 and invoices[0]["status"] == "issued"
    snapshot = o.get(f"/wholesale/invoices/{invoices[0]['id']}").json()["data"]["snapshot"]
    assert snapshot["cgst_total"] == "297.50" and snapshot["sgst_total"] == "297.50"
    assert snapshot["igst_total"] == "0.00" and snapshot["lines"][0]["hsn_code"] == "10063010"


def test_low_stock_creates_one_supplier_purchase_order_draft(wholesale_org):
    o = wholesale_org
    movement = o.post("/wholesale/inventory/movements", {"product_id": o.prem["id"], "kind": "adjustment", "quantity": "-90"}).json()["data"]
    assert Decimal(str(movement["on_hand"])) == Decimal("10") and movement["purchase_order_drafts_created"] == 1
    orders = o.get("/wholesale/purchase-orders").json()["data"]
    assert len(orders) == 1
    assert orders[0]["status"] == "draft" and orders[0]["supplier"] == o.supplier["name"]
    assert Decimal(str(orders[0]["lines"][0]["quantity"])) == Decimal("10")
    pending = o.get("/approvals?status=pending").json()["data"]
    po_approval = next(item for item in pending if item["action_type"] == "wholesale.review_purchase_order")
    assert o.post(f"/approvals/{po_approval['id']}/approve", {}).status_code == 200
    duplicate = o.post("/wholesale/inventory/movements", {"product_id": o.prem["id"], "kind": "adjustment", "quantity": "-1"}).json()["data"]
    assert duplicate["purchase_order_drafts_created"] == 0
    assert len(o.get("/wholesale/purchase-orders").json()["data"]) == 1


def test_idempotency_key_prevents_duplicate_drafts(wholesale_org):
    o = wholesale_org
    body = {"workflow": "create_order_draft", "input": {"message": "5 bags of premium basmati rice for Rahul"}}
    h = {**o.h, "Idempotency-Key": "abc-123"}
    r1 = o.c.post("/api/v1/ai/workspaces/wholesale/run", headers=h, json=body).json()["data"]
    r2 = o.c.post("/api/v1/ai/workspaces/wholesale/run", headers=h, json=body).json()["data"]
    assert r1["order_id"] == r2["order_id"] and r2.get("idempotent_replay")


def test_deterministic_calculations():
    calc = compute_lines([{"quantity": 3, "unit_price": Decimal("10.10"), "tax_rate": 18}, {"quantity": 2, "unit_price": Decimal("5"), "tax_rate": 0}])
    assert calc["subtotal"] == Decimal("40.30") and calc["tax_total"] == Decimal("5.45") and calc["total"] == Decimal("45.75")
    names = [("1", "Premium Basmati Rice"), ("2", "Standard Basmati Rice")]
    assert len(match_candidates("basmati", names, drop_stop=True)) == 2
    assert [m[0] for m in match_candidates("premium basmati", names, drop_stop=True)] == ["1"]


def test_dashboard_and_receivables(wholesale_org):
    d = wholesale_org.get("/wholesale/dashboard").json()["data"]
    assert d["draft_orders"] == 0 and len(d["stock"]) == 2 and "estimate" in d["margin_note"]
