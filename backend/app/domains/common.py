import re
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.retrieval.local import Citation
from app.core.errors import NotFound, ValidationFailed
from app.models.platform import Approval, Chunk, Document, Record
from app.services import approvals, audit
from app.services.scope import get_scoped, scoped

MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}
_NUM = re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})\b")
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_TEXT = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(MONTHS) + r")[a-z]*,?\s+(\d{4})\b", re.I)


def _mk(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def parse_dates(text: str) -> list[tuple[date, int]]:
    """Find dates with their char offsets. Numeric dates are read day-first (dd/mm/yyyy)."""
    found: list[tuple[date, int]] = []
    for m in _NUM.finditer(text):
        d = _mk(int(m[3]), int(m[2]), int(m[1]))
        if d:
            found.append((d, m.start()))
    for m in _ISO.finditer(text):
        d = _mk(int(m[1]), int(m[2]), int(m[3]))
        if d:
            found.append((d, m.start()))
    for m in _TEXT.finditer(text):
        d = _mk(int(m[3]), MONTHS[m[2].lower()], int(m[1]))
        if d:
            found.append((d, m.start()))
    return sorted(found, key=lambda x: x[1])


def load_ready_document(db: Session, tenant_id: str, document_id: str) -> tuple[Document, list[Chunk]]:
    doc = get_scoped(db, Document, document_id, tenant_id)
    if doc.status != "ready":
        raise ValidationFailed(f"'{doc.filename}' is not ready (status: {doc.status}). Wait for processing or retry extraction.")
    chunks = list(db.scalars(select(Chunk).where(Chunk.tenant_id == tenant_id, Chunk.document_id == doc.id).order_by(Chunk.ordinal)))
    return doc, chunks


def cite(doc: Document, ch: Chunk, snippet: str | None = None) -> Citation:
    return Citation(ch.source_id, doc.id, doc.filename, ch.page, ch.section, (snippet or ch.text)[:400])


def get_record(db: Session, tenant_id: str, workspace: str, kind: str, record_id: str) -> Record:
    rec = db.scalar(scoped(Record, tenant_id).where(Record.id == record_id, Record.workspace == workspace, Record.kind == kind))
    if not rec:
        raise NotFound(f"{kind.replace('_', ' ').title()} not found")
    return rec


def draft_with_approval(rc, *, kind: str, title: str, data: dict, proposed: dict, evidence: list, rationale: str,
                        sources: list, original_input: dict | None = None) -> tuple[Record, Approval]:
    rec = Record(tenant_id=rc.tenant_id, workspace=rc.workspace, kind=kind, title=title[:300], status="draft", data=data, created_by=rc.user_id)
    rc.db.add(rec)
    rc.db.flush()
    appr = approvals.create_approval(
        rc.db, tenant_id=rc.tenant_id, user_id=rc.user_id, workspace=rc.workspace, action_type="record.promote", title=title,
        proposed=proposed, original_input=original_input or {}, evidence=evidence, rationale=rationale, sources=sources,
        target_type="record", target_id=rec.id, run_id=rc.run_id, is_demo=rc.provider.is_mock)
    return rec, appr


@approvals.approval_handler("record.promote")
def _promote(db: Session, appr: Approval) -> None:
    rec = get_scoped(db, Record, appr.target_id, appr.tenant_id)
    rec.status = "approved"
    rec.data = {**rec.data, "approved_content": appr.proposed}
    audit.record(db, tenant_id=appr.tenant_id, user_id=appr.reviewer_id, action="record.approved", entity_type="record", entity_id=rec.id)
