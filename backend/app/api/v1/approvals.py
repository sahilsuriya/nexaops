from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Ctx, ensure_workspace, require
from app.db.session import get_db
from app.models.platform import Approval
from app.schemas.common import ok, paged
from app.services import approvals as svc
from app.services.scope import get_scoped, page_params, scoped

router = APIRouter(prefix="/approvals", tags=["approvals"])


class DecisionIn(BaseModel):
    comment: str | None = Field(default=None, max_length=2000)


class EditIn(BaseModel):
    proposed: dict


def out(a: Approval) -> dict:
    return {c: getattr(a, c) for c in ("id", "workspace", "action_type", "title", "status", "target_type", "target_id", "proposed", "original_input", "evidence", "rationale", "sources",
                                        "run_id", "created_by", "reviewer_id", "reviewed_at", "review_comment", "is_demo_generated", "created_at")} | {"notice": "AI-generated — verify before acting."}


def _load(db: Session, ctx: Ctx, aid: str) -> Approval:
    a = get_scoped(db, Approval, aid, ctx.tenant_id)
    ensure_workspace(ctx, a.workspace)
    return a


@router.get("")
def list_approvals(page: int = 1, page_size: int = 25, status: str | None = None, workspace: str | None = None, ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    stmt = scoped(Approval, ctx.tenant_id).where(Approval.workspace.in_(ctx.allowed_workspaces()))
    if status:
        stmt = stmt.where(Approval.status == status)
    if workspace:
        stmt = stmt.where(Approval.workspace == workspace)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    off, size = page_params(page, page_size)
    return paged([out(a) for a in db.scalars(stmt.order_by(Approval.created_at.desc()).offset(off).limit(size))], total or 0, page, size)


@router.get("/{approval_id}")
def detail(approval_id: str, ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    return ok(out(_load(db, ctx, approval_id)))


@router.post("/{approval_id}/approve")
def approve(approval_id: str, body: DecisionIn, ctx: Ctx = Depends(require("approve")), db: Session = Depends(get_db)):
    a = svc.decide(db, _load(db, ctx, approval_id), ctx.user.id, "approve", body.comment)
    db.commit()
    return ok(out(a))


@router.post("/{approval_id}/reject")
def reject(approval_id: str, body: DecisionIn, ctx: Ctx = Depends(require("approve")), db: Session = Depends(get_db)):
    a = svc.decide(db, _load(db, ctx, approval_id), ctx.user.id, "reject", body.comment)
    db.commit()
    return ok(out(a))


@router.post("/{approval_id}/request-changes")
def request_changes(approval_id: str, body: DecisionIn, ctx: Ctx = Depends(require("approve")), db: Session = Depends(get_db)):
    a = svc.decide(db, _load(db, ctx, approval_id), ctx.user.id, "request_changes", body.comment)
    db.commit()
    return ok(out(a))


@router.patch("/{approval_id}")
def edit(approval_id: str, body: EditIn, ctx: Ctx = Depends(require("approve")), db: Session = Depends(get_db)):
    a = svc.edit(db, _load(db, ctx, approval_id), ctx.user.id, body.proposed)
    db.commit()
    return ok(out(a))
