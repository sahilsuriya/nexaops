import difflib
import re

from pydantic import Field

from app.ai.providers.mock import mock_handler
from app.ai.retrieval.local import Citation
from app.ai.workflows.base import AIWorkflow, RunContext, WorkflowOutput
from app.core.errors import ValidationFailed
from app.domains.common import cite, draft_with_approval, load_ready_document, parse_dates
from app.models.platform import Document
from app.services.documents import document_text
from app.services.scope import scoped

_PARTY = re.compile(r"\b(Petitioner|Respondent|Plaintiff|Defendant|Claimant|Appellant|Complainant)\s*[:\-]\s*([A-Z][\w .,&'-]{2,80})")
_CASE_NO = re.compile(r"\b(?:Case|Suit|Petition|Complaint)\s*(?:No\.?|Number)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-. ]{2,30})", re.I)


class ChronologyOut(WorkflowOutput):
    issues: list[str] = Field(default_factory=list)
    checklist: list[str] = Field(default_factory=list)


def _sentence_around(text: str, pos: int) -> str:
    start = max(text.rfind(".", 0, pos), text.rfind("\n", 0, pos)) + 1
    end_candidates = [i for i in (text.find(".", pos + 10), text.find("\n", pos)) if i != -1]
    end = min(end_candidates) if end_candidates else len(text)
    return re.sub(r"\s+", " ", text[start : end + 1]).strip()[:240]


class Chronology(AIWorkflow):
    workspace = "legal"
    name = "chronology"
    prompt_key = "legal.chronology"
    output_model = ChronologyOut

    def validate_input(self, payload: dict) -> dict:
        return payload

    def gather_context(self, rc: RunContext) -> dict:
        ids = rc.payload.get("document_ids") or [d.id for d in rc.db.scalars(scoped(Document, rc.tenant_id).where(Document.workspace == "legal", Document.status == "ready"))]
        if not ids:
            raise ValidationFailed("Upload case documents to the Legal workspace first")
        events, parties, case_numbers, citations = [], [], [], []
        for did in ids:
            doc, chunks = load_ready_document(rc.db, rc.tenant_id, did)
            for ch in chunks:
                for d, pos in parse_dates(ch.text):
                    c = cite(doc, ch, _sentence_around(ch.text, pos))
                    events.append({"date": d.isoformat(), "event": c.snippet, "source_id": ch.source_id, "filename": doc.filename, "page": ch.page})
                    citations.append(c)
                parties += [{"role": m[1], "name": m[2].strip(" .,"), "source_id": ch.source_id} for m in _PARTY.finditer(ch.text)]
                case_numbers += [m[1].strip() for m in _CASE_NO.finditer(ch.text)]
        events.sort(key=lambda e: e["date"])
        rc.payload["_citations"] = citations
        return {"events": events[:80], "parties": parties[:20], "case_numbers": sorted(set(case_numbers))[:10], "document_count": len(ids),
                "date_note": "Numeric dates were read as day/month/year; verify against originals."}

    def retrieve(self, rc, facts) -> list[Citation]:
        seen, out = set(), []
        for c in rc.payload.get("_citations", []):
            if c.source_id not in seen:
                seen.add(c.source_id)
                out.append(c)
        return out[:40]

    def finalize(self, rc, facts, out: ChronologyOut, sources) -> dict:
        content = {"events": facts["events"], "parties": facts["parties"], "case_numbers": facts["case_numbers"], "summary": out.summary, "issues": out.issues, "checklist": out.checklist}
        rec, appr = draft_with_approval(
            rc, kind="chronology", title=f"Chronology draft ({len(facts['events'])} events)", data=content, proposed=content,
            evidence=[{"type": "event", **e} for e in facts["events"][:10]], rationale="Dates, parties and case numbers were extracted by pattern matching and linked to page-level sources. For lawyer review only.",
            sources=[s.dict() for s in sources[:10]])
        return {"record_id": rec.id, "approval_id": appr.id, "chronology": facts["events"], "parties": facts["parties"], "case_numbers": facts["case_numbers"],
                "issues": out.issues, "checklist": out.checklist, "summary": out.summary, "questions": out.questions, "lawyer_review_required": True}


@mock_handler("legal.chronology")
def _mock(ctx: dict) -> dict:
    ev = ctx["events"]
    span = f" from {ev[0]['date']} to {ev[-1]['date']}" if ev else ""
    return {"summary": f"{len(ev)} dated events found across {ctx['document_count']} document(s){span}. Each entry links to its source page.",
            "evidence_status": "supported" if ev else "insufficient", "questions": [] if ev else ["No dates were found in the selected documents."],
            "cited_source_ids": list(dict.fromkeys(e["source_id"] for e in ev))[:20],
            "issues": ["needs verification: legal significance of each event has not been assessed."],
            "checklist": ["Verify every date against the original document", "Confirm party names and roles", "Lawyer review before any external use"]}


def compare_documents(db, tenant_id: str, doc_a: str, doc_b: str) -> dict:
    a, _ = load_ready_document(db, tenant_id, doc_a)
    b, _ = load_ready_document(db, tenant_id, doc_b)
    ta = "\n".join(c.text for c in document_text(db, tenant_id, a.id)).splitlines()
    tb = "\n".join(c.text for c in document_text(db, tenant_id, b.id)).splitlines()
    changes = []
    for line in difflib.unified_diff(ta, tb, lineterm="", n=0):
        if line.startswith(("+++", "---", "@@")):
            continue
        changes.append({"type": "added" if line[0] == "+" else "removed", "text": line[1:][:400]})
    return {"a": a.filename, "b": b.filename, "added": sum(c["type"] == "added" for c in changes), "removed": sum(c["type"] == "removed" for c in changes), "changes": changes[:300]}
