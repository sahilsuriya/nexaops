from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import ROLE_PERMISSIONS, Ctx, get_ctx
from app.core.config import get_settings
from app.core.errors import Forbidden
from app.db.session import get_db
from app.models.platform import Membership, Tenant
from app.schemas import auth as s
from app.schemas.common import ok
from app.services import auth as svc

router = APIRouter(prefix="/auth", tags=["auth"])


def _me(ctx: Ctx, db: Session) -> dict:
    tenants = db.execute(
        select(Tenant.id, Tenant.name, Membership.role).join(Membership, Membership.tenant_id == Tenant.id).where(Membership.user_id == ctx.user.id)
    ).all()
    perms = ROLE_PERMISSIONS.get(ctx.role, set())
    return {
        "user": {"id": ctx.user.id, "email": ctx.user.email, "full_name": ctx.user.full_name},
        "tenant": {"id": ctx.tenant.id, "name": ctx.tenant.name, "is_demo": ctx.tenant.is_demo, "plan": ctx.tenant.plan},
        "role": ctx.role,
        "permissions": ["*"] if "*" in perms else sorted(perms),
        "workspaces": ctx.allowed_workspaces(),
        "tenants": [{"id": t.id, "name": t.name, "role": t.role} for t in tenants],
    }


def _session_payload(db: Session, user, tenant_id: str) -> dict:
    tokens = svc.issue_tokens(db, user, tenant_id)
    db.commit()
    return tokens


@router.post("/register", status_code=201)
def register(body: s.RegisterIn, db: Session = Depends(get_db)):
    user, tenant = svc.register(db, body.email, body.password, body.full_name, body.organisation, body.workspaces)
    tokens = _session_payload(db, user, tenant.id)
    return ok({**tokens, "tenant_id": tenant.id})


@router.post("/login")
def login(body: s.LoginIn, db: Session = Depends(get_db)):
    user, tenant_id = svc.login(db, body.email, body.password, body.tenant_id)
    return ok({**_session_payload(db, user, tenant_id), "tenant_id": tenant_id})


@router.post("/refresh")
def refresh(body: s.RefreshIn, db: Session = Depends(get_db)):
    _, tokens = svc.refresh(db, body.refresh_token)
    db.commit()
    return ok(tokens)


@router.post("/logout", status_code=204)
def logout(body: s.RefreshIn, db: Session = Depends(get_db)):
    svc.logout(db, body.refresh_token)
    db.commit()


@router.get("/me")
def me(ctx: Ctx = Depends(get_ctx), db: Session = Depends(get_db)):
    return ok(_me(ctx, db))


@router.post("/switch-tenant")
def switch_tenant(body: dict, ctx: Ctx = Depends(get_ctx), db: Session = Depends(get_db)):
    tid = body.get("tenant_id")
    if not db.scalar(select(Membership.id).where(Membership.user_id == ctx.user.id, Membership.tenant_id == tid)):
        raise Forbidden("You are not a member of that organisation")
    return ok({**_session_payload(db, ctx.user, tid), "tenant_id": tid})


@router.post("/forgot-password")
def forgot(body: s.ForgotIn, db: Session = Depends(get_db)):
    token = svc.start_password_reset(db, body.email)
    db.commit()
    # Email delivery is mocked: the token is only returned in development so the flow can be tested.
    dev_token = token if (token and get_settings().is_dev) else None
    return ok({"message": "If that email exists, a reset link has been sent.", "dev_reset_token": dev_token})


@router.post("/reset-password")
def reset(body: s.ResetIn, db: Session = Depends(get_db)):
    svc.finish_password_reset(db, body.token, body.password)
    db.commit()
    return ok({"message": "Password updated. Sign in with your new password."})


@router.post("/accept-invite", status_code=201)
def accept_invite(body: s.AcceptInviteIn, db: Session = Depends(get_db)):
    user, tenant_id = svc.accept_invitation(db, body.token, body.password, body.full_name)
    tokens = _session_payload(db, user, tenant_id)
    return ok({**tokens, "tenant_id": tenant_id})
