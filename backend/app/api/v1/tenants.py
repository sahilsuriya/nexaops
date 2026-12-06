from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Ctx, get_ctx, require
from app.core.config import get_settings
from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.db.session import get_db
from app.domains.registry import WORKSPACES
from app.models.platform import Membership, Tenant, User
from app.schemas.auth import InviteIn
from app.schemas.common import ok
from app.services import audit
from app.services import auth as svc

router = APIRouter(prefix="/tenants", tags=["tenants"])


class TenantIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    workspaces: list[str] = Field(default_factory=list)


class MemberPatch(BaseModel):
    role: str | None = None
    workspaces: list[str] | None = None


def _same_tenant(ctx: Ctx, tenant_id: str) -> None:
    if ctx.tenant_id != tenant_id:
        raise NotFound("Organisation not found")


@router.get("")
def my_tenants(ctx: Ctx = Depends(get_ctx), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Tenant, Membership.role).join(Membership, Membership.tenant_id == Tenant.id).where(Membership.user_id == ctx.user.id)
    ).all()
    return ok([{"id": t.id, "name": t.name, "role": r, "enabled_workspaces": t.enabled_workspaces, "is_demo": t.is_demo} for t, r in rows])


@router.post("", status_code=201)
def create_tenant(body: TenantIn, ctx: Ctx = Depends(get_ctx), db: Session = Depends(get_db)):
    tenant = svc.create_tenant(db, ctx.user, body.name, body.workspaces)
    db.commit()
    return ok({"id": tenant.id, "name": tenant.name})


@router.patch("/{tenant_id}/workspaces")
def set_workspaces(tenant_id: str, body: dict, ctx: Ctx = Depends(require("manage_members")), db: Session = Depends(get_db)):
    _same_tenant(ctx, tenant_id)
    chosen = [w for w in body.get("workspaces", []) if w in WORKSPACES]
    if not chosen:
        raise ValidationFailed("Choose at least one workspace")
    ctx.tenant.enabled_workspaces = chosen
    audit.record(db, tenant_id=tenant_id, user_id=ctx.user.id, action="tenant.workspaces_changed", detail={"workspaces": chosen})
    db.commit()
    return ok({"enabled_workspaces": chosen})


@router.get("/{tenant_id}/members")
def list_members(tenant_id: str, ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    _same_tenant(ctx, tenant_id)
    rows = db.execute(
        select(Membership, User).join(User, User.id == Membership.user_id).where(Membership.tenant_id == tenant_id)
    ).all()
    return ok([{"id": m.id, "user_id": u.id, "email": u.email, "full_name": u.full_name, "role": m.role, "workspaces": m.workspaces} for m, u in rows])


@router.post("/{tenant_id}/members/invite", status_code=201)
def invite(tenant_id: str, body: InviteIn, ctx: Ctx = Depends(require("manage_members")), db: Session = Depends(get_db)):
    _same_tenant(ctx, tenant_id)
    token = svc.create_invitation(db, tenant_id, ctx.user.id, body.email, body.role)
    db.commit()
    # Development-safe invitation: no email is sent; the token is shown only in development.
    return ok({"email": body.email, "role": body.role, "dev_invite_token": token if get_settings().is_dev else None})


@router.patch("/{tenant_id}/members/{member_id}")
def update_member(tenant_id: str, member_id: str, body: MemberPatch, ctx: Ctx = Depends(require("manage_members")), db: Session = Depends(get_db)):
    _same_tenant(ctx, tenant_id)
    m = db.scalar(select(Membership).where(Membership.id == member_id, Membership.tenant_id == tenant_id))
    if not m:
        raise NotFound("Member not found")
    if body.role:
        if body.role not in svc.ROLES:
            raise ValidationFailed("Unknown role")
        if m.user_id == ctx.user.id and body.role != "tenant_admin":
            raise Conflict("You cannot remove your own admin role")
        m.role = body.role
    if body.workspaces is not None:
        m.workspaces = [w for w in body.workspaces if w in WORKSPACES]
    audit.record(db, tenant_id=tenant_id, user_id=ctx.user.id, action="member.updated", entity_type="membership", entity_id=m.id, detail={"role": m.role})
    db.commit()
    return ok({"id": m.id, "role": m.role, "workspaces": m.workspaces})


@router.delete("/{tenant_id}/members/{member_id}", status_code=204)
def remove_member(tenant_id: str, member_id: str, ctx: Ctx = Depends(require("manage_members")), db: Session = Depends(get_db)):
    _same_tenant(ctx, tenant_id)
    m = db.scalar(select(Membership).where(Membership.id == member_id, Membership.tenant_id == tenant_id))
    if not m:
        raise NotFound("Member not found")
    if m.user_id == ctx.user.id:
        raise Forbidden("You cannot remove yourself")
    db.delete(m)
    audit.record(db, tenant_id=tenant_id, user_id=ctx.user.id, action="member.removed", entity_id=member_id)
    db.commit()
