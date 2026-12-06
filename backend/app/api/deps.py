from dataclasses import dataclass

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Forbidden, Unauthorized
from app.core.security import decode_token
from app.db.session import get_db
from app.domains.registry import WORKSPACES
from app.models.platform import Membership, Tenant, User

bearer = HTTPBearer(auto_error=False)

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "tenant_admin": {"*"},
    "manager": {"read", "view_audit", "view_reports", "export"},
    "operator": {"read", "write", "upload", "run_ai", "view_reports"},
    "reviewer": {"read", "approve", "view_reports"},
}


@dataclass
class Ctx:
    user: User
    tenant: Tenant
    membership: Membership

    @property
    def tenant_id(self) -> str:
        return self.tenant.id

    @property
    def role(self) -> str:
        return self.membership.role

    def can(self, perm: str) -> bool:
        perms = ROLE_PERMISSIONS.get(self.role, set())
        return "*" in perms or perm in perms

    def allowed_workspaces(self) -> list[str]:
        enabled = [w for w in (self.tenant.enabled_workspaces or []) if w in WORKSPACES]
        granted = self.membership.workspaces or enabled
        return [w for w in enabled if w in granted]


def get_ctx(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> Ctx:
    if creds is None:
        raise Unauthorized("Authentication required")
    try:
        payload = decode_token(creds.credentials, "access")
    except jwt.PyJWTError as exc:
        raise Unauthorized("Invalid or expired token") from exc
    user = db.get(User, payload["sub"])
    tenant = db.get(Tenant, payload["tid"])
    if not user or not user.is_active or not tenant:
        raise Unauthorized("Account not available")
    # Membership is re-checked on every request so role changes and removals take effect immediately.
    membership = db.scalar(
        select(Membership).where(Membership.user_id == user.id, Membership.tenant_id == tenant.id)
    )
    if not membership:
        raise Forbidden("No access to this organisation")
    return Ctx(user=user, tenant=tenant, membership=membership)


def require(*perms: str):
    def dep(ctx: Ctx = Depends(get_ctx)) -> Ctx:
        if not all(ctx.can(p) for p in perms):
            raise Forbidden("Your role does not allow this action")
        return ctx

    return dep


def ensure_workspace(ctx: Ctx, key: str) -> None:
    if key not in WORKSPACES:
        from app.core.errors import NotFound

        raise NotFound("Unknown workspace")
    if key not in ctx.allowed_workspaces():
        raise Forbidden("This workspace is not available to you")
