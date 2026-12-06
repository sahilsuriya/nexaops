"""Workspace-specific endpoints that are not plain CRUD."""

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy.orm import Session

from app.ai.providers.registry import provider_for_tenant
from app.ai.workflows.base import execute
from app.ai.workflows.registry import get_workflow
from app.api.deps import Ctx, ensure_workspace, require
from app.core.errors import ValidationFailed
from app.db.session import get_db
from app.domains.common import get_record
from app.domains.legal.workflow import compare_documents
from app.domains.manufacturing.analytics import analyse, read_rows
from app.models.platform import Record
from app.schemas.common import ok
from app.services import audit
from app.services import documents as docs
from app.services.extraction import ExtractionError
from app.services.storage import get_store

router = APIRouter(tags=["domain-actions"])


@router.post("/insurance/claims/{claim_id}/review")
def review_claim(claim_id: str, ctx: Ctx = Depends(require("run_ai")), db: Session = Depends(get_db)):
    ensure_workspace(ctx, "insurance")
    claim = get_record(db, ctx.tenant_id, "insurance", "claim", claim_id)
    payload = {"policy_document_id": claim.data.get("policy_document_id"), "claim_document_ids": claim.data.get("claim_document_ids", []), "claim_id": claim.id}
    return ok(execute(db, get_workflow("insurance", "claim_review"), tenant_id=ctx.tenant_id, user_id=ctx.user.id, payload=payload, provider=provider_for_tenant(db, ctx.tenant_id)))


@router.get("/legal/compare")
def compare(doc_a: str = Query(...), doc_b: str = Query(...), ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    ensure_workspace(ctx, "legal")
    return ok(compare_documents(db, ctx.tenant_id, doc_a, doc_b))


@router.post("/manufacturing/production/import", status_code=201)
async def import_production(file: UploadFile = File(...), title: str | None = Form(default=None), ctx: Ctx = Depends(require("upload")), db: Session = Depends(get_db)):
    ensure_workspace(ctx, "manufacturing")
    data = await file.read(21 * 1024 * 1024)
    doc = docs.create_document(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, workspace="manufacturing", filename=file.filename or "", content_type=file.content_type, data=data)
    ext = doc.filename.rsplit(".", 1)[-1].lower()
    try:
        header, rows = read_rows(get_store().path(ctx.tenant_id, doc.stored_name), ext)
    except ExtractionError as exc:
        doc.status, doc.error = "failed", str(exc)[:500]
        db.commit()
        raise ValidationFailed(str(exc)) from exc
    doc.status = "ready"
    summary = analyse(rows)
    rec = Record(tenant_id=ctx.tenant_id, workspace="manufacturing", kind="production_import", title=title or doc.filename, status="active", created_by=ctx.user.id,
                 data={"columns": header, "rows": rows, "source_document_id": doc.id, "rows_total": len(rows)})
    db.add(rec)
    db.flush()
    audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="production.imported", entity_type="record", entity_id=rec.id, detail={"rows": len(rows), "quality_issues": summary["data_quality_issue_count"]})
    db.commit()
    return ok({"import_id": rec.id, "rows": len(rows), "data_quality_issue_count": summary["data_quality_issue_count"], "data_quality_issues": summary["data_quality_issues"][:10]})


@router.get("/manufacturing/analytics")
def mfg_analytics(import_id: str = Query(...), ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    ensure_workspace(ctx, "manufacturing")
    rec = get_record(db, ctx.tenant_id, "manufacturing", "production_import", import_id)
    return ok(analyse(rec.data["rows"]))
