from app.domains.manufacturing.analytics import analyse
from app.seed import INS_BILL, INS_BILL2, INS_DISCH, INS_FORM, INS_POLICY, LEGAL, SOIL
from tests.conftest import make_org


def doc(o, ws, name, text):
    d = o.upload(ws, name, text.encode()).json()["data"]
    assert o.get(f"/documents/{d['id']}/status").json()["data"]["status"] == "ready"
    return d["id"]


def run(o, ws, wf, payload):
    r = o.post(f"/ai/workspaces/{ws}/run", {"workflow": wf, "input": payload})
    assert r.status_code == 200, r.text
    return r.json()["data"]


def approve(o, res):
    assert o.post(f"/approvals/{res['approval_id']}/approve", {}).status_code == 200


def test_legal_chronology_with_page_references_and_compare(org):
    a = doc(org, "legal", "case.txt", LEGAL)
    res = run(org, "legal", "chronology", {"document_ids": [a]})
    dates = [e["date"] for e in res["chronology"]]
    assert dates == sorted(dates) and "2025-01-12" in dates and "2025-04-15" in dates and "2025-06-10" in dates
    assert all(e["source_id"].startswith(a) and e["page"] == 1 and e["filename"] == "case.txt" for e in res["chronology"])
    assert res["case_numbers"] and any(p["role"] == "Petitioner" for p in res["parties"]) and res["lawyer_review_required"]
    rec = org.get("/legal/timelines").json()["data"][0]
    assert rec["status"] == "draft"  # a draft until approved
    approve(org, res)
    assert org.get(f"/legal/timelines/{rec['id']}").json()["data"]["status"] == "approved"
    b = doc(org, "legal", "case_v2.txt", LEGAL.replace("19/03/2025", "25/03/2025"))
    diff = org.get("/legal/compare", params={"doc_a": a, "doc_b": b}).json()["data"]
    assert diff["added"] == 1 and diff["removed"] == 1


def test_insurance_review_flags_without_deciding(org):
    pol = doc(org, "insurance", "policy.txt", INS_POLICY)
    ids = [doc(org, "insurance", n, t) for n, t in (("form.txt", INS_FORM), ("inv1.txt", INS_BILL), ("inv2.txt", INS_BILL2), ("dis.txt", INS_DISCH))]
    claim = org.post("/insurance/claims", {"data": {"claim_ref": "C-1", "policy_document_id": pol, "claim_document_ids": ids}}).json()["data"]
    res = org.post(f"/insurance/claims/{claim['id']}/review").json()["data"]
    assert "Identity proof" in res["missing_items"]
    assert any(d["type"] == "duplicate_invoice_number" and d["flag"] == "needs investigation" for d in res["discrepancies"])
    assert res["clauses"] and res["clauses"][0]["page"] == 1 and "NOT DECIDED" in res["decision"]
    blob = str(res).lower()
    assert "claim is approved" not in blob and "claim is rejected" not in blob
    assert org.get("/insurance/claim-reviews").json()["data"][0]["status"] == "draft"


def test_agriculture_soil_extraction_has_no_dosages(org):
    did = doc(org, "agriculture", "soil.txt", SOIL)
    res = run(org, "agriculture", "soil_report", {"document_id": did, "crop": "soybean"})
    vals = {v["parameter"]: v for v in res["values"]}
    assert vals["pH"]["value"] == 8.1 and vals["Nitrogen"]["rating_in_report"] == "low" and vals["EC"]["range_in_report"] == [0.0, 1.0]
    assert vals["pH"]["range_in_report"] is None  # no invented reference ranges
    assert res["agronomist_questions"] and res["expert_confirmation_required"]
    nonsense = doc(org, "agriculture", "other.txt", "Meeting minutes about lunch.")
    assert run(org, "agriculture", "soil_report", {"document_id": nonsense})["evidence_status"] == "insufficient"


def _process(org):
    return org.post("/government/processes", {"title": "Business registration", "data": {
        "summary": "demo", "steps": ["a"], "eligibility": [{"field": "entity_type", "in": ["partnership", "company"], "text": "Supported entity"}],
        "required_documents": [{"name": "Identity proof", "doc_type": "id_proof"}, {"name": "Partnership deed", "doc_type": "agreement", "when": {"field": "entity_type", "equals": "partnership"}}],
        "source": {"title": "Demo guide", "url": "https://example.gov/x", "published": "2025-01-01", "last_verified": "2020-01-01"}}}).json()["data"]


def test_government_checklist_missing_items_and_stale_source(org):
    proc = _process(org)
    idp = doc(org, "government", "id.txt", "Identity Proof\nName: A Person\nID Number: 123")
    res = run(org, "government", "checklist", {"process_id": proc["id"], "answers": {"entity_type": "partnership"}, "document_ids": [idp]})
    status = {d["name"]: d["status"] for d in res["required_documents"]}
    assert status == {"Identity proof": "provided", "Partnership deed": "missing"}
    assert res["missing_documents"] == ["Partnership deed"] and res["source"]["url"] and res["source_possibly_stale"]
    assert "not filed" in res["status"].lower() and any(f["field"] == "Name" for f in res["detected_fields"])
    other = run(org, "government", "checklist", {"process_id": proc["id"], "answers": {"entity_type": "company"}})
    assert [d["name"] for d in other["required_documents"]] == ["Identity proof"]


def test_manufacturing_import_summary_and_work_order_draft(org):
    csv = open("sample_data/production_sample.csv", "rb").read()
    r = org.c.post("/api/v1/manufacturing/production/import", headers=org.h, files={"file": ("p.csv", csv, "text/csv")})
    assert r.status_code == 201 and r.json()["data"]["data_quality_issue_count"] >= 1
    imp = r.json()["data"]["import_id"]
    an = org.get("/manufacturing/analytics", params={"import_id": imp}).json()["data"]
    assert an["anomalies"] and an["downtime_by_reason"][0]["reason"] in ("bearing failure", "changeover")
    res = run(org, "manufacturing", "shift_summary", {"import_id": imp})
    assert res["observations"] and res["data_quality_issues"]
    assert res["draft_work_orders"], "mechanical downtime should draft a work order"
    wo = org.get("/manufacturing/work-orders").json()["data"][0]
    assert wo["status"] == "draft"
    approve(org, {"approval_id": res["draft_work_orders"][0]["approval_id"]})
    assert org.get(f"/manufacturing/work-orders/{wo['id']}").json()["data"]["status"] == "approved"
    bad = org.c.post("/api/v1/manufacturing/production/import", headers=org.h, files={"file": ("bad.csv", b"x,y\n1,2\n", "text/csv")})
    assert bad.status_code == 422 and "Missing required column" in bad.json()["error"]["message"]


def test_analytics_unit():
    rows = [{"date": "d", "line": "L", "shift": "A", "units_produced": str(u), "target_units": "100", "downtime_minutes": "0", "downtime_reason": "", "defects": "1"} for u in (95, 96, 94, 95, 97, 96, 40)]
    rows.append({"date": "d", "line": "L", "shift": "A", "units_produced": "abc", "target_units": "100"})
    a = analyse(rows)
    assert a["rows_analysed"] == 7 and a["data_quality_issue_count"] == 1 and len(a["anomalies"]) == 1 and a["anomalies"][0]["attainment_pct"] == 40.0


def test_construction_report_flags_schedule_and_requires_approval(org):
    proj = org.post("/construction/projects", {"data": {"name": "Tower", "milestones": [{"name": "Slab", "due_date": "2020-01-01", "percent_complete": 50}],
                                                          "budget_lines": [{"name": "Concrete", "planned": 100, "actual": 120}]}}).json()["data"]
    photo = org.upload("construction", "site.txt", b"photo placeholder text").json()["data"]["id"]
    res = run(org, "construction", "daily_report", {"project_id": proj["id"], "notes": "Slab shuttering completed. Rain stopped work for two hours.", "progress_percent": 55, "document_ids": [photo]})
    assert res["schedule"]["overdue_milestones"][0]["name"] == "Slab" and res["schedule"]["budget_variance"][0]["variance_pct"] == 20.0
    assert res["report"]["observed"] and res["report"]["inferred"] and "not configured" in res["photo_analysis"]
    assert org.get("/construction/reports").json()["data"][0]["status"] == "draft"
    assert org.post("/construction/reports", {"data": {}}).status_code == 403  # AI-only kinds cannot be hand-created as approved


def test_records_validation_and_pagination(org):
    assert org.post("/agriculture/farms", {"data": {"name": "F"}}).status_code == 422  # region missing
    for i in range(3):
        assert org.post("/agriculture/farms", {"data": {"name": f"Farm {i}", "region": "Demo"}}).status_code == 201
    page = org.get("/agriculture/farms", params={"page": 1, "page_size": 2, "sort": "title"}).json()
    assert len(page["data"]) == 2 and page["meta"]["total"] == 3
    assert org.get("/nonsense/things").status_code == 404
    other = make_org(org.c)
    other.delete(f"/tenants/{other.tenant_id}/members/x")  # no crash on unknown member
