from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.retrieval.local import get_retriever
from app.api.deps import Ctx, ensure_workspace, require
from app.core.config import get_settings
from app.core.errors import Conflict, ValidationFailed
from app.db.session import get_db
from app.models.platform import Document
from app.schemas.common import ok, paged
from app.services import documents as svc
from app.services.scope import get_scoped, page_params, scoped

router = APIRouter(prefix="/documents", tags=["documents"])


def out(d: Document) -> dict:
    return {"id": d.id, "workspace": d.workspace, "filename": d.filename, "mime_type": d.mime_type, "size_bytes": d.size_bytes, "checksum": d.checksum, "status": d.status,
            "error": d.error, "doc_type": d.doc_type, "page_count": d.page_count, "attempts": d.attempts, "created_at": d.created_at, "uploader_id": d.uploader_id}


@router.post("/upload", status_code=202)
async def upload(background: BackgroundTasks, workspace: str = Form(...), file: UploadFile = File(...), ctx: Ctx = Depends(require("upload")), db: Session = Depends(get_db)):
    ensure_workspace(ctx, workspace)
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)  # read one byte past the limit so oversize files are detected without loading them fully
    if len(data) > limit:
        raise ValidationFailed(f"File exceeds {get_settings().max_upload_mb} MB limit")
    doc = svc.create_document(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, workspace=workspace, filename=file.filename or "", content_type=file.content_type, data=data)
    db.commit()
    background.add_task(svc.process_document, doc.id, ctx.tenant_id)
    return ok(out(doc))


@router.get("")
def list_documents(page: int = 1, page_size: int = 25, workspace: str | None = None, status: str | None = None, doc_type: str | None = None, q: str | None = None,
                   ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    stmt = scoped(Document, ctx.tenant_id).where(Document.workspace.in_(ctx.allowed_workspaces()))
    if workspace:
        ensure_workspace(ctx, workspace)
        stmt = stmt.where(Document.workspace == workspace)
    if status:
        stmt = stmt.where(Document.status == status)
    if doc_type:
        stmt = stmt.where(Document.doc_type == doc_type)
    if q:
        stmt = stmt.where(Document.filename.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    off, size = page_params(page, page_size)
    return paged([out(d) for d in db.scalars(stmt.order_by(Document.created_at.desc()).offset(off).limit(size))], total or 0, page, size)


@router.get("/search")
def search(q: str = Query(min_length=2), workspace: str | None = None, ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    spaces = [workspace] if workspace else ctx.allowed_workspaces()
    if workspace:
        ensure_workspace(ctx, workspace)
    hits = get_retriever().search(db, ctx.tenant_id, q, workspaces=spaces, limit=10)
    return ok([h.dict() for h in hits])


def _doc(db: Session, ctx: Ctx, document_id: str) -> Document:
    d = get_scoped(db, Document, document_id, ctx.tenant_id)
    ensure_workspace(ctx, d.workspace)
    return d


@router.get("/{document_id}")
def detail(document_id: str, ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    d = _doc(db, ctx, document_id)
    chunks = svc.document_text(db, ctx.tenant_id, d.id)
    return ok({**out(d), "chunks": [{"source_id": c.source_id, "page": c.page, "section": c.section, "text": c.text} for c in chunks]})


@router.get("/{document_id}/status")
def status(document_id: str, ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    d = _doc(db, ctx, document_id)
    return ok({"id": d.id, "status": d.status, "error": d.error, "attempts": d.attempts})


@router.post("/{document_id}/retry", status_code=202)
def retry(document_id: str, background: BackgroundTasks, ctx: Ctx = Depends(require("upload")), db: Session = Depends(get_db)):
    d = _doc(db, ctx, document_id)
    if d.status not in ("failed", "pending"):
        raise Conflict("Only failed or pending documents can be retried")
    background.add_task(svc.process_document, d.id, ctx.tenant_id)
    return ok({"id": d.id, "status": "pending"})


@router.delete("/{document_id}", status_code=204)
def delete(document_id: str, ctx: Ctx = Depends(require("write")), db: Session = Depends(get_db)):
    _doc(db, ctx, document_id)
    svc.delete_document(db, ctx.tenant_id, ctx.user.id, document_id)
    db.commit()
