import re
from collections import Counter

from pydantic import Field

from app.ai.providers.mock import mock_handler
from app.ai.retrieval.local import Citation, get_retriever
from app.ai.workflows.base import AIWorkflow, RunContext, WorkflowOutput
from app.core.errors import ValidationFailed
from app.domains.common import draft_with_approval, load_ready_document, parse_dates
from app.services.classify import classify_text

REQUIRED = {"claim_form": "Claim form", "invoice": "Itemised invoice/bill", "discharge_summary": "Discharge summary", "id_proof": "Identity proof"}
_POLICY_NO = re.compile(r"Policy\s*(?:No\.?|Number)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{4,24})", re.I)
_INV_NO = re.compile(r"(?:Invoice|Bill)\s*(?:No\.?|Number)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{2,24})", re.I)
_AMOUNT = re.compile(r"(?:Total|Net)\s*(?:Amount|Payable)?\s*[:\-]?\s*(?:Rs\.?|₹|INR)?\s*([\d,]+(?:\.\d+)?)", re.I)
_ADM = re.compile(r"Date of Admission\s*[:\-]?\s*(\S+(?:\s+\w+\s+\d{4})?)", re.I)
_DIS = re.compile(r"Date of Discharge\s*[:\-]?\s*(\S+(?:\s+\w+\s+\d{4})?)", re.I)
_PERIOD = re.compile(r"Policy\s*Period\s*[:\-]?\s*(.{6,60}?)\s*(?:to|-|–)\s*(.{6,40})", re.I)


class ReviewOut(WorkflowOutput):
    review_notes: list[str] = Field(default_factory=list)
    missing_information_questions: list[str] = Field(default_factory=list)


def _first_date(text: str):
    d = parse_dates(text)
    return d[0][0] if d else None


def analyse(db, tenant_id: str, policy_id: str, claim_ids: list[str]) -> dict:
    pdoc, pchunks = load_ready_document(db, tenant_id, policy_id)
    ptext = "\n".join(c.text for c in pchunks)
    policy_no = (_POLICY_NO.search(ptext) or [None, None])[1]
    period = _PERIOD.search(ptext)
    start, end = (_first_date(period.group(1)), _first_date(period.group(2))) if period else (None, None)
    docs, invoices, discrepancies, adm, dis = [], [], [], None, None
    claim_policy_nos = set()
    for cid in claim_ids:
        doc, chunks = load_ready_document(db, tenant_id, cid)
        text = "\n".join(c.text for c in chunks)
        dtype = doc.doc_type if doc.doc_type and doc.doc_type != "other" else classify_text(doc.filename, text)
        docs.append({"document_id": doc.id, "filename": doc.filename, "type": dtype})
        if m := _POLICY_NO.search(text):
            claim_policy_nos.add(m.group(1))
        for ch in chunks:
            if m := _INV_NO.search(ch.text):
                amt = _AMOUNT.search(ch.text)
                invoices.append({"number": m.group(1), "amount": float(amt.group(1).replace(",", "")) if amt else None, "filename": doc.filename, "page": ch.page, "source_id": ch.source_id})
            if m := _ADM.search(ch.text):
                adm = _first_date(m.group(1)) or adm
            if m := _DIS.search(ch.text):
                dis = _first_date(m.group(1)) or dis
    present = {d["type"] for d in docs}
    checklist = [{"item": label, "key": key, "status": "provided" if key in present else "missing"} for key, label in REQUIRED.items()]
    dupes = [n for n, c in Counter(i["number"] for i in invoices).items() if c > 1]
    if dupes:
        discrepancies.append({"flag": "needs investigation", "type": "duplicate_invoice_number", "detail": f"Invoice number(s) {', '.join(dupes)} appear more than once."})
    if adm and dis and dis < adm:
        discrepancies.append({"flag": "needs investigation", "type": "date_order", "detail": f"Discharge date {dis} is before admission date {adm}."})
    if adm and start and end and not (start <= adm <= end):
        discrepancies.append({"flag": "needs investigation", "type": "outside_policy_period", "detail": f"Admission date {adm} is outside the policy period {start} to {end}."})
    if policy_no and claim_policy_nos and policy_no not in claim_policy_nos:
        discrepancies.append({"flag": "needs investigation", "type": "policy_number_mismatch", "detail": f"Policy document shows {policy_no}; claim documents show {', '.join(sorted(claim_policy_nos))}."})
    return {"policy": {"filename": pdoc.filename, "policy_number": policy_no, "period_start": str(start) if start else None, "period_end": str(end) if end else None},
            "documents": docs, "checklist": checklist, "invoices": invoices, "admission_date": str(adm) if adm else None, "discharge_date": str(dis) if dis else None,
            "discrepancies": discrepancies, "invoice_total": round(sum(i["amount"] or 0 for i in invoices), 2), "_policy_doc": pdoc.id}


class ClaimReview(AIWorkflow):
    workspace = "insurance"
    name = "claim_review"
    prompt_key = "insurance.claim_review"
    output_model = ReviewOut

    def validate_input(self, payload: dict) -> dict:
        if not payload.get("policy_document_id") or not payload.get("claim_document_ids"):
            raise ValidationFailed("Select one policy document and at least one claim document")
        return payload

    def gather_context(self, rc: RunContext) -> dict:
        return analyse(rc.db, rc.tenant_id, rc.payload["policy_document_id"], rc.payload["claim_document_ids"])

    def retrieve(self, rc, facts) -> list[Citation]:
        r = get_retriever()
        out: dict[str, Citation] = {}
        for q in ("exclusions not covered", "waiting period", "documents required claim", "sum insured limit"):
            for c in r.search(rc.db, rc.tenant_id, q, workspaces=["insurance"], document_ids=[facts["_policy_doc"]], limit=2):
                out[c.source_id] = c
        return list(out.values())

    def finalize(self, rc, facts, out: ReviewOut, sources) -> dict:
        missing = [c["item"] for c in facts["checklist"] if c["status"] == "missing"]
        public = {k: v for k, v in facts.items() if not k.startswith("_")}
        content = {**public, "clauses": [s.dict() for s in sources], "review_notes": out.review_notes, "missing_information_questions": out.missing_information_questions, "summary": out.summary,
                   "decision": "NOT DECIDED — final decision rests with authorised claims staff"}
        rec, appr = draft_with_approval(rc, kind="claim_review", title=f"Claim review draft — {facts['policy'].get('policy_number') or 'policy'}", data=content, proposed=content,
                                        evidence=[{"type": "checklist", **c} for c in facts["checklist"]] + [{"type": "discrepancy", **d} for d in facts["discrepancies"]],
                                        rationale="Checklist and discrepancy flags are deterministic comparisons of extracted fields. Clause text is quoted from the uploaded policy. No claim decision is made.",
                                        sources=[s.dict() for s in sources])
        return {"record_id": rec.id, "approval_id": appr.id, "checklist": facts["checklist"], "discrepancies": facts["discrepancies"], "missing_items": missing,
                "clauses": [s.dict() for s in sources], "review_notes": out.review_notes, "missing_information_questions": out.missing_information_questions,
                "summary": out.summary, "questions": out.questions, "decision": content["decision"]}


@mock_handler("insurance.claim_review")
def _mock(ctx: dict) -> dict:
    missing = [c["item"] for c in ctx["checklist"] if c["status"] == "missing"]
    notes = [f"{d['type'].replace('_', ' ')}: {d['detail']} (needs investigation)" for d in ctx["discrepancies"]]
    return {"summary": f"{len(ctx['documents'])} claim document(s) reviewed: {len(missing)} checklist item(s) missing, {len(ctx['discrepancies'])} item(s) flagged as needing investigation. No decision is made by this tool.",
            "evidence_status": "supported" if ctx["documents"] else "insufficient", "questions": [], "cited_source_ids": [s["source_id"] for s in ctx.get("sources", [])],
            "review_notes": notes or ["No inconsistencies were detected by the automated checks."], "missing_information_questions": [f"Please provide: {m}." for m in missing]}
