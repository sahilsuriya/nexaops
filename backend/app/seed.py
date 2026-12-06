"""Synthetic demo tenant. Development only; contains no real people, patients, citizens or companies."""

import random
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.domains.registry import WORKSPACES
from app.domains.wholesale import service as w
from app.models.platform import Membership, Record, Tenant, User
from app.models.wholesale import Customer, CustomerPrice, InventoryMovement, Invoice, Product
from app.services import documents as docs

DEMO_EMAIL = "demo@nexaops.local"
DEMO_PASSWORD = "DemoPass123!"
DEMO_USERS = [(DEMO_EMAIL, "Demo Admin", "tenant_admin"), ("operator@nexaops.local", "Demo Operator", "operator"), ("reviewer@nexaops.local", "Demo Reviewer", "reviewer"), ("manager@nexaops.local", "Demo Manager", "manager")]
D = date.today()


def _d(offset: int) -> str:
    return (D + timedelta(days=offset)).strftime("%d/%m/%Y")


LEGAL = """Case No: DEMO/CS/101/2025
Petitioner: Demo Traders Pvt Ltd
Respondent: Sample Logistics LLP
Agreement dated 12/01/2025 between the parties for transport services.
The first delivery was due on 01/03/2025 but was delayed until 19/03/2025.
Legal notice dated 02/04/2025 was sent by the Petitioner demanding compensation.
The Respondent replied on 15 April 2025 denying liability.
The matter was listed for hearing on 2025-06-10 before the Demo District Court.
"""
INS_POLICY = """Policy Schedule
Policy Number: DEMO-POL-778
Policy Period: 01/04/2025 to 31/03/2026
Sum Insured: Rs 300000
Exclusions: Cosmetic procedures and pre-existing conditions within the waiting period are not covered.
Waiting Period: 30 days from policy start for illness claims.
Documents required for a claim: claim form, itemised invoice, discharge summary and identity proof.
"""
INS_FORM = "Claim Form\nClaim Number: DEMO-CLM-55\nClaimant: Demo Claimant\nPolicy Number: DEMO-POL-778\nThis claim form is submitted for hospital expenses.\n"
INS_BILL = "Invoice No: INV-8841\nHospital: Demo General Hospital\nTotal Amount: Rs 82,500\nPolicy Number: DEMO-POL-778\n"
INS_BILL2 = "Invoice No: INV-8841\nHospital: Demo General Hospital\nTotal Amount: Rs 82,500\n"
INS_DISCH = "Discharge Summary\nDate of Admission: 10/05/2025\nDate of Discharge: 14/05/2025\nPolicy Number: DEMO-POL-778\n"
SOIL = """Soil Test Report (Demo)
Sample: Plot A, Demo District
pH : 8.1 Rating: Slightly alkaline
EC : 0.42 dS/m Rating: Normal range 0.0-1.0
Organic Carbon : 0.38 % Rating: Low
Available Nitrogen : 182 kg/ha Rating: Low
Available Phosphorus : 21 kg/ha Rating: Medium
Available Potassium : 310 kg/ha Rating: High
Zinc : 0.4 ppm Rating: Deficient
"""
SITE_NOTES = "Daily site report. Labour present: 24. Slab shuttering completed on block B. Rain stopped work for two hours."
GOV_ID = "Identity Proof\nName: Demo Applicant\nID Number: DEMO-ID-0001\n"


def _doc(db, tenant_id, user_id, ws, name, text):
    d = docs.create_document(db, tenant_id=tenant_id, user_id=user_id, workspace=ws, filename=name, content_type="text/plain", data=text.encode())
    db.commit()
    docs.process_document(d.id, tenant_id)
    return d


def _production_rows() -> list[dict]:
    rnd = random.Random(7)
    rows = []
    for day in range(10):
        for line in ("Line 1", "Line 2"):
            for shift in ("A", "B"):
                target = 1000
                units = int(rnd.gauss(930, 35))
                down = rnd.choice([0, 0, 10, 20, 35])
                rows.append({"date": (D - timedelta(days=10 - day)).isoformat(), "line": line, "shift": shift, "units_produced": str(units), "target_units": str(target), "downtime_minutes": str(down),
                             "downtime_reason": "bearing failure" if down >= 35 else ("changeover" if down else ""), "defects": str(rnd.randint(2, 15)), "defect_type": rnd.choice(["scratch", "dimension", "label"])})
    rows[-3]["units_produced"] = "540"  # deliberate outlier for the anomaly demo
    rows[4]["units_produced"] = ""  # deliberate data-quality issue
    return rows


def seed_demo() -> None:
    if not get_settings().is_dev:
        return
    db = SessionLocal()
    try:
        if db.scalar(select(Tenant.id).where(Tenant.slug == "demo-org")):
            return
        t = Tenant(name="Demo Organisation (synthetic data)", slug="demo-org", enabled_workspaces=list(WORKSPACES), is_demo=True, plan="demo")
        db.add(t)
        db.flush()
        users = {}
        for email, name, role in DEMO_USERS:
            u = User(email=email, full_name=name, password_hash=hash_password(DEMO_PASSWORD))
            db.add(u)
            db.flush()
            db.add(Membership(user_id=u.id, tenant_id=t.id, role=role, workspaces=[]))
            users[role] = u
        admin = users["tenant_admin"]
        # --- wholesale
        specs = [("RICE-P", "Premium Basmati Rice (25kg bag)", "grain", 2100, 2450, 5, 30), ("RICE-S", "Standard Basmati Rice (25kg bag)", "grain", 1700, 1950, 5, 30),
                 ("OIL-15", "Sunflower Oil (15L tin)", "oil", 1900, 2150, 5, 20), ("SUG-50", "Sugar (50kg bag)", "sweetener", 2000, 2200, 5, 25), ("DAL-T", "Toor Dal (30kg bag)", "pulses", 3000, 3350, 5, 15)]
        prods = {}
        for sku, name, cat, cost, price, tax, thr in specs:
            p = Product(tenant_id=t.id, sku=sku, name=name, category=cat, unit="tin" if "OIL" in sku else "bag", purchase_cost=Decimal(cost), selling_price=Decimal(price), tax_rate=Decimal(tax), reorder_threshold=Decimal(thr))
            db.add(p)
            db.flush()
            prods[sku] = p
        for sku, qty in {"RICE-P": 200, "RICE-S": 120, "OIL-15": 30, "SUG-50": 300, "DAL-T": 80}.items():
            db.add(InventoryMovement(tenant_id=t.id, product_id=prods[sku].id, kind="opening", quantity=Decimal(qty)))
        custs = {}
        for name, days, tier in (("Rahul General Stores", 30, "gold"), ("Rohan Foods", 15, "standard"), ("Sai Kirana", 0, "standard")):
            c = Customer(tenant_id=t.id, name=name, contact="demo contact (synthetic)", address="Demo Market Road", credit_days=days, price_tier=tier)
            db.add(c)
            db.flush()
            custs[name] = c
        db.add(CustomerPrice(tenant_id=t.id, customer_id=custs["Rahul General Stores"].id, product_id=prods["RICE-P"].id, price=Decimal("2380")))
        db.flush()
        history = [("Rohan Foods", "SUG-50", 40, -25), ("Sai Kirana", "RICE-S", 25, -45), ("Rahul General Stores", "OIL-15", 28, -8)]
        for n, (cname, sku, qty, off) in enumerate(history, start=1):
            p, c = prods[sku], custs[cname]
            order = w.create_draft_order(db, tenant_id=t.id, user_id=admin.id, customer=c, source_text="seed history", evidence={},
                                         lines=[{"product_id": p.id, "product_name": p.name, "quantity": qty, "unit_price": p.selling_price, "price_source": "list_price", "tax_rate": p.tax_rate}])
            w.confirm_order(db, order)
            issue = D + timedelta(days=off)
            paid = order.total / 2 if cname == "Rohan Foods" else Decimal("0")
            db.add(Invoice(tenant_id=t.id, number=f"INV-{n:05d}", customer_id=c.id, order_id=order.id, issue_date=issue, due_date=issue + timedelta(days=c.credit_days), total=order.total, paid=paid, status="issued"))
        # --- construction
        db.add(Record(tenant_id=t.id, workspace="construction", kind="project", title="Demo Residential Block B", status="active", created_by=admin.id, data={
            "name": "Demo Residential Block B", "location": "Demo City",
            "milestones": [{"name": "Foundation", "due_date": (D - timedelta(days=60)).isoformat(), "percent_complete": 100}, {"name": "Ground floor slab", "due_date": (D - timedelta(days=9)).isoformat(), "percent_complete": 80},
                           {"name": "First floor columns", "due_date": (D + timedelta(days=10)).isoformat(), "percent_complete": 10}],
            "budget_lines": [{"name": "Concrete", "planned": 1200000, "actual": 1310000}, {"name": "Steel", "planned": 900000, "actual": 880000}, {"name": "Labour", "planned": 700000, "actual": 705000}]}))
        db.add(Record(tenant_id=t.id, workspace="construction", kind="issue", title="Water ponding near block B", status="active", data={"title": "Water ponding near block B", "severity": "medium"}))
        # --- agriculture / government / insurance / manufacturing records
        db.add(Record(tenant_id=t.id, workspace="agriculture", kind="farm", title="Demo Farm 1", status="active", data={"name": "Demo Farm 1", "region": "Demo District (coarse)", "crops": ["soybean"], "irrigation": "drip"}))
        db.add(Record(tenant_id=t.id, workspace="legal", kind="matter", title="Demo Traders v. Sample Logistics", status="active", data={"title": "Demo Traders v. Sample Logistics", "client": "Demo Traders Pvt Ltd"}))
        db.add(Record(tenant_id=t.id, workspace="government", kind="process", title="Business registration (demo catalogue entry)", status="active", data={
            "summary": "Register a small business entity (synthetic demo content, not an official requirement).",
            "steps": ["Prepare identity and address proofs", "Prepare business proof", "Fill the application on the official portal", "Pay the fee and keep the acknowledgement"],
            "eligibility": [{"field": "age_18_plus", "equals": "yes", "text": "Applicant is 18 or older"}, {"field": "entity_type", "in": ["sole_proprietor", "partnership", "company"], "text": "Entity type is supported"}],
            "required_documents": [{"name": "Identity proof of applicant", "doc_type": "id_proof"}, {"name": "Address proof of business premises", "doc_type": "address_proof"},
                                   {"name": "Partnership deed", "doc_type": "agreement", "when": {"field": "entity_type", "equals": "partnership"}}, {"name": "Certificate of incorporation", "doc_type": "business_proof", "when": {"field": "entity_type", "equals": "company"}}],
            "source": {"title": "Demo Business Registration Guide", "url": "https://example.gov/demo/business-registration", "published": (D - timedelta(days=200)).isoformat(), "last_verified": (D - timedelta(days=20)).isoformat()}}))
        rows = _production_rows()
        db.add(Record(tenant_id=t.id, workspace="manufacturing", kind="production_import", title="Demo production log (10 days)", status="active", data={"columns": list(rows[0]), "rows": rows, "rows_total": len(rows)}))
        db.commit()
        # --- documents (extracted for real by the normal pipeline)
        _doc(db, t.id, admin.id, "legal", "demo_case_file.txt", LEGAL)
        _doc(db, t.id, admin.id, "agriculture", "demo_soil_test.txt", SOIL)
        _doc(db, t.id, admin.id, "insurance", "demo_policy.txt", INS_POLICY)
        _doc(db, t.id, admin.id, "insurance", "demo_claim_form.txt", INS_FORM)
        _doc(db, t.id, admin.id, "insurance", "demo_invoice_1.txt", INS_BILL)
        _doc(db, t.id, admin.id, "insurance", "demo_invoice_2.txt", INS_BILL2)
        _doc(db, t.id, admin.id, "insurance", "demo_discharge_summary.txt", INS_DISCH)
        _doc(db, t.id, admin.id, "construction", "demo_site_notes.txt", SITE_NOTES)
        _doc(db, t.id, admin.id, "government", "demo_identity_proof.txt", GOV_ID)
    finally:
        db.close()


if __name__ == "__main__":
    from app.db.session import init_db

    init_db()
    seed_demo()
    print("Demo data ready. Sign in as", DEMO_EMAIL)
