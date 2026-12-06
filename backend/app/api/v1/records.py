from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Ctx, ensure_workspace, require
from app.core.errors import Forbidden, NotFound, ValidationFailed
from app.db.session import get_db
from app.domains.records import AI_ONLY, KINDS, STATUSES, alias_to_kind
from app.models.platform import Record
from app.schemas.common import ok, paged
from app.services import audit
from app.services.scope import page_params, scoped

router = APIRouter(tags=["records"])


class RecordIn(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    status: str = "active"
    data: dict[str, Any] = Field(default_factory=dict)


class RecordPatch(BaseModel):
    title: str | None = None
    status: str | None = None
    data: dict[str, Any] | None = None


def out(r: Record) -> dict:
    return {"id": r.id, "workspace": r.workspace, "kind": r.kind, "title": r.title, "status": r.status, "data": r.data, "created_at": r.created_at, "updated_at": r.updated_at}


def _kind(ctx: Ctx, ws: str, alias: str) -> str:
    ensure_workspace(ctx, ws)
    kind = alias_to_kind(ws, alias)
    if not kind:
        raise NotFound("Unknown record type")
    return kind


def _validate(kind: str, ws: str, body_data: dict, title: str | None) -> str:
    missing = [f for f in KINDS[ws][kind]["required"] if body_data.get(f) in (None, "", [])]
    if missing:
        raise ValidationFailed("Missing required field(s): " + ", ".join(missing))
    t = title or body_data.get("name") or body_data.get("title") or body_data.get("claim_ref") or body_data.get("policy_number")
    if not t:
        raise ValidationFailed("A title is required")
    return str(t)[:300]


@router.get("/{workspace}/{alias}")
def list_records(workspace: str, alias: str, page: int = 1, page_size: int = 25, status: str | None = None, q: str | None = None,
                 sort: str = Query("-created_at", pattern="^-?(created_at|title|status)$"), ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    kind = _kind(ctx, workspace, alias)
    stmt = scoped(Record, ctx.tenant_id).where(Record.workspace == workspace, Record.kind == kind)
    if status:
        stmt = stmt.where(Record.status == status)
    if q:
        stmt = stmt.where(Record.title.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    col = getattr(Record, sort.lstrip("-"))
    stmt = stmt.order_by(col.desc() if sort.startswith("-") else col.asc())
    off, size = page_params(page, page_size)
    return paged([out(r) for r in db.scalars(stmt.offset(off).limit(size))], total or 0, page, size)


@router.post("/{workspace}/{alias}", status_code=201)
def create_record(workspace: str, alias: str, body: RecordIn, ctx: Ctx = Depends(require("write")), db: Session = Depends(get_db)):
    kind = _kind(ctx, workspace, alias)
    if kind in AI_ONLY:
        raise Forbidden("This record is created by running its AI workflow and approving the draft")
    if body.status not in STATUSES - {"approved"}:
        raise ValidationFailed("Invalid status")
    title = _validate(kind, workspace, body.data, body.title)
    rec = Record(tenant_id=ctx.tenant_id, workspace=workspace, kind=kind, title=title, status=body.status, data=body.data, created_by=ctx.user.id)
    db.add(rec)
    db.flush()
    audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="record.created", entity_type=kind, entity_id=rec.id)
    db.commit()
    return ok(out(rec))


def _get(db: Session, ctx: Ctx, workspace: str, kind: str, rid: str) -> Record:
    rec = db.scalar(scoped(Record, ctx.tenant_id).where(Record.id == rid, Record.workspace == workspace, Record.kind == kind))
    if not rec:
        raise NotFound("Record not found")
    return rec


@router.get("/{workspace}/{alias}/{rid}")
def get_record(workspace: str, alias: str, rid: str, ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    return ok(out(_get(db, ctx, workspace, _kind(ctx, workspace, alias), rid)))


@router.put("/{workspace}/{alias}/{rid}")
def update_record(workspace: str, alias: str, rid: str, body: RecordPatch, ctx: Ctx = Depends(require("write")), db: Session = Depends(get_db)):
    kind = _kind(ctx, workspace, alias)
    rec = _get(db, ctx, workspace, kind, rid)
    if rec.status == "approved":
        raise Forbidden("Approved records are locked; create a new draft instead")
    if body.status:
        if body.status not in STATUSES - {"approved"}:
            raise ValidationFailed("Status 'approved' is only set through the approval queue")
        rec.status = body.status
    if body.data is not None:
        _validate(kind, workspace, body.data, body.title or rec.title) if kind not in AI_ONLY else None
        rec.data = body.data
    if body.title:
        rec.title = body.title[:300]
    audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="record.updated", entity_type=kind, entity_id=rec.id)
    db.commit()
    return ok(out(rec))


@router.delete("/{workspace}/{alias}/{rid}", status_code=204)
def delete_record(workspace: str, alias: str, rid: str, ctx: Ctx = Depends(require("write")), db: Session = Depends(get_db)):
    kind = _kind(ctx, workspace, alias)
    rec = _get(db, ctx, workspace, kind, rid)
    if rec.status == "approved":
        raise Forbidden("Approved records cannot be deleted")
    db.delete(rec)
    audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="record.deleted", entity_type=kind, entity_id=rid)
    db.commit()
