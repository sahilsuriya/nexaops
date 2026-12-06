import re
from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Conflict, Unauthorized, ValidationFailed
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    new_opaque_token,
    verify_password,
)
from app.domains.registry import WORKSPACES
from app.models.platform import Invitation, Membership, PasswordReset, RefreshToken, Tenant, User
from app.services import audit

_DUMMY_HASH = hash_password("not-a-real-password-1")
ROLES = ("tenant_admin", "manager", "operator", "reviewer")


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "org"
    return base[:60]


def issue_tokens(db: Session, user: User, tenant_id: str) -> dict:
    access = create_access_token(user.id, tenant_id)
    refresh, jti = create_refresh_token(user.id, tenant_id)
    exp = datetime.now(UTC) + timedelta(days=get_settings().refresh_token_days)
    db.add(RefreshToken(id=jti, user_id=user.id, tenant_id=tenant_id, expires_at=exp))
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "expires_in": get_settings().access_token_minutes * 60,
    }


def create_tenant(db: Session, user: User, name: str, workspaces: list[str]) -> Tenant:
    chosen = [w for w in workspaces if w in WORKSPACES] or list(WORKSPACES)
    slug = _slugify(name)
    n = 1
    while db.scalar(select(Tenant.id).where(Tenant.slug == slug)):
        n += 1
        slug = f"{_slugify(name)[:50]}-{n}"
    tenant = Tenant(name=name.strip(), slug=slug, enabled_workspaces=chosen)
    db.add(tenant)
    db.flush()
    db.add(Membership(user_id=user.id, tenant_id=tenant.id, role="tenant_admin", workspaces=[]))
    audit.record(db, tenant_id=tenant.id, user_id=user.id, action="tenant.created", entity_type="tenant", entity_id=tenant.id)
    return tenant


def register(db: Session, email: str, password: str, full_name: str, organisation: str, workspaces: list[str]) -> tuple[User, Tenant]:
    if db.scalar(select(User.id).where(User.email == email)):
        raise Conflict("An account with this email already exists")
    user = User(email=email, full_name=full_name.strip(), password_hash=hash_password(password))
    db.add(user)
    db.flush()
    tenant = create_tenant(db, user, organisation, workspaces)
    return user, tenant


def login(db: Session, email: str, password: str, tenant_id: str | None) -> tuple[User, str]:
    user = db.scalar(select(User).where(User.email == email))
    # Always run a hash comparison so response time does not reveal whether the email exists.
    ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)
    if not user or not ok or not user.is_active:
        raise Unauthorized("Incorrect email or password")
    memberships = list(db.scalars(select(Membership).where(Membership.user_id == user.id)))
    if not memberships:
        raise Unauthorized("This account has no organisation")
    chosen = next((m for m in memberships if m.tenant_id == tenant_id), None) if tenant_id else memberships[0]
    if chosen is None:
        raise Unauthorized("You are not a member of that organisation")
    audit.record(db, tenant_id=chosen.tenant_id, user_id=user.id, action="auth.login", entity_type="user", entity_id=user.id)
    return user, chosen.tenant_id


def refresh(db: Session, token: str) -> tuple[User, dict]:
    try:
        payload = decode_token(token, "refresh")
    except jwt.PyJWTError as exc:
        raise Unauthorized("Invalid or expired refresh token") from exc
    row = db.get(RefreshToken, payload["jti"])
    if not row or row.revoked:
        raise Unauthorized("Refresh token revoked")
    user = db.get(User, payload["sub"])
    if not user or not user.is_active:
        raise Unauthorized("Account not available")
    if not db.scalar(select(Membership.id).where(Membership.user_id == user.id, Membership.tenant_id == payload["tid"])):
        raise Unauthorized("Membership removed")
    row.revoked = True  # rotate on every use
    return user, issue_tokens(db, user, payload["tid"])


def logout(db: Session, token: str) -> None:
    try:
        payload = decode_token(token, "refresh")
    except jwt.PyJWTError:
        return
    row = db.get(RefreshToken, payload["jti"])
    if row:
        row.revoked = True


def start_password_reset(db: Session, email: str) -> str | None:
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        return None
    token = new_opaque_token()
    db.add(PasswordReset(user_id=user.id, token_hash=hash_token(token), expires_at=datetime.now(UTC) + timedelta(hours=1)))
    return token


def finish_password_reset(db: Session, token: str, password: str) -> None:
    row = db.scalar(select(PasswordReset).where(PasswordReset.token_hash == hash_token(token)))
    if not row or row.used or _aware(row.expires_at) < datetime.now(UTC):
        raise ValidationFailed("Reset link is invalid or expired")
    user = db.get(User, row.user_id)
    user.password_hash = hash_password(password)
    row.used = True
    for rt in db.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked.is_(False))):
        rt.revoked = True


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def create_invitation(db: Session, tenant_id: str, inviter_id: str, email: str, role: str) -> str:
    if role not in ROLES:
        raise ValidationFailed("Unknown role")
    token = new_opaque_token()
    db.add(Invitation(tenant_id=tenant_id, email=email, role=role, token_hash=hash_token(token), expires_at=datetime.now(UTC) + timedelta(days=7)))
    audit.record(db, tenant_id=tenant_id, user_id=inviter_id, action="member.invited", detail={"email": email, "role": role})
    return token


def accept_invitation(db: Session, token: str, password: str, full_name: str) -> tuple[User, str]:
    inv = db.scalar(select(Invitation).where(Invitation.token_hash == hash_token(token)))
    if not inv or inv.accepted or _aware(inv.expires_at) < datetime.now(UTC):
        raise ValidationFailed("Invitation is invalid or expired")
    user = db.scalar(select(User).where(User.email == inv.email))
    if user is None:
        user = User(email=inv.email, full_name=full_name.strip(), password_hash=hash_password(password))
        db.add(user)
        db.flush()
    elif not verify_password(password, user.password_hash):
        raise Unauthorized("Use your existing password to join")
    if not db.scalar(select(Membership.id).where(Membership.user_id == user.id, Membership.tenant_id == inv.tenant_id)):
        db.add(Membership(user_id=user.id, tenant_id=inv.tenant_id, role=inv.role, workspaces=[]))
    inv.accepted = True
    audit.record(db, tenant_id=inv.tenant_id, user_id=user.id, action="member.joined", entity_type="user", entity_id=user.id)
    return user, inv.tenant_id
