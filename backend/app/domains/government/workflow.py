import re
from datetime import date

from pydantic import Field

from app.ai.providers.mock import mock_handler
from app.ai.workflows.base import AIWorkflow, RunContext, WorkflowOutput
from app.core.errors import ValidationFailed
from app.domains.common import draft_with_approval, get_record, load_ready_document
from app.services.classify import classify_text

STALE_DAYS = 180
_KV = re.compile(r"^\s*([A-Za-z][A-Za-z /]{2,30}?)\s*:\s*(\S.{1,80})$")


class ChecklistOut(WorkflowOutput):
    official_requirements: list[str] = Field(default_factory=list)
    general_guidance: list[str] = Field(default_factory=list)


def evaluate(process_data: dict, answers: dict, provided_types: set[str], today: date) -> dict:
    eligibility = []
    for rule in process_data.get("eligibility", []):
        ans = answers.get(rule["field"])
        if ans in (None, ""):
            status = "unknown"
        elif "equals" in rule:
            status = "met" if str(ans).lower() == str(rule["equals"]).lower() else "not_met"
        elif "in" in rule:
            status = "met" if str(ans).lower() in [str(x).lower() for x in rule["in"]] else "not_met"
        else:
            status = "unknown"
        eligibility.append({"rule": rule["text"], "field": rule["field"], "status": status})
    required = []
    for d in process_data.get("required_documents", []):
        cond = d.get("when")
        if cond and str(answers.get(cond["field"], "")).lower() != str(cond["equals"]).lower():
            continue
        required.append({"name": d["name"], "doc_type": d.get("doc_type"), "status": "provided" if d.get("doc_type") in provided_types else "missing"})
    src = process_data.get("source", {})
    stale = False
    try:
        stale = (today - date.fromisoformat(src["last_verified"])).days > STALE_DAYS
    except (KeyError, ValueError):
        stale = True
    return {"eligibility": eligibility, "required_documents": required, "source": src, "source_possibly_stale": stale}


class BuildChecklist(AIWorkflow):
    workspace = "government"
    name = "checklist"
    prompt_key = "government.checklist"
    output_model = ChecklistOut

    def validate_input(self, payload: dict) -> dict:
        if not payload.get("process_id"):
            raise ValidationFailed("Choose a process")
        payload["answers"] = payload.get("answers") or {}
        return payload

    def gather_context(self, rc: RunContext) -> dict:
        proc = get_record(rc.db, rc.tenant_id, "government", "process", rc.payload["process_id"])
        types, detected = set(), []
        for did in rc.payload.get("document_ids") or []:
            doc, chunks = load_ready_document(rc.db, rc.tenant_id, did)
            types.add(doc.doc_type if doc.doc_type and doc.doc_type != "other" else classify_text(doc.filename, " ".join(c.text for c in chunks[:3])))
            for ch in chunks[:5]:
                for line in ch.text.splitlines():
                    if m := _KV.match(line):
                        detected.append({"field": m.group(1).strip(), "value": m.group(2).strip(), "document": doc.filename, "page": ch.page})
        ev = evaluate(proc.data, rc.payload["answers"], types, date.today())
        return {"process": proc.title, "steps": proc.data.get("steps", []), "summary_official": proc.data.get("summary", ""), **ev, "detected_fields": detected[:25], "answers": rc.payload["answers"]}

    def finalize(self, rc, facts, out: ChecklistOut, sources) -> dict:
        missing = [d["name"] for d in facts["required_documents"] if d["status"] == "missing"]
        content = {"process": facts["process"], "required_documents": facts["required_documents"], "eligibility": facts["eligibility"], "source": facts["source"],
                   "detected_fields": facts["detected_fields"], "official_requirements": out.official_requirements, "general_guidance": out.general_guidance, "summary": out.summary,
                   "status": "DRAFT — not filed or submitted anywhere"}
        rec, appr = draft_with_approval(rc, kind="checklist", title=f"Checklist — {facts['process']}", data=content, proposed=content,
                                        evidence=[{"type": "required_document", **d} for d in facts["required_documents"]], sources=[],
                                        rationale="Requirements come from the dated knowledge-base entry shown in the source. Nothing is submitted by this tool.")
        return {"record_id": rec.id, "approval_id": appr.id, **{k: content[k] for k in ("required_documents", "eligibility", "source", "detected_fields", "official_requirements", "general_guidance", "status")},
                "missing_documents": missing, "source_possibly_stale": facts["source_possibly_stale"], "summary": out.summary, "questions": out.questions}


@mock_handler("government.checklist")
def _mock(ctx: dict) -> dict:
    missing = [d["name"] for d in ctx["required_documents"] if d["status"] == "missing"]
    src = ctx["source"]
    unknown = [e["rule"] for e in ctx["eligibility"] if e["status"] == "unknown"]
    return {"summary": f"{ctx['process']}: {len(ctx['required_documents']) - len(missing)} of {len(ctx['required_documents'])} required documents provided; {len(missing)} missing.",
            "evidence_status": "supported", "questions": [f"Please answer: {u}" for u in unknown], "cited_source_ids": [],
            "official_requirements": [f"{d['name']} (per {src.get('title', 'knowledge base')}, last verified {src.get('last_verified', 'unknown')})" for d in ctx["required_documents"]],
            "general_guidance": ["General guidance (not an official requirement): keep scanned copies legible and consistent with names on the application.", "Check the official portal for current fees and forms before applying."]}
