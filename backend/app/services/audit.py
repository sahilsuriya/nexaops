from sqlalchemy.orm import Session

from app.core.logging import request_id_var
from app.models.platform import AuditLog

_SENSITIVE = {"password", "token", "secret", "api_key", "text"}


def _clean(detail: dict | None) -> dict:
    return {k: v for k, v in (detail or {}).items() if k.lower() not in _SENSITIVE}


def record(
    db: Session,
    *,
    tenant_id: str,
    action: str,
    user_id: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    detail: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            tenant_id=tenant_id,
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            detail=_clean(detail),
            request_id=request_id_var.get(),
        )
    )
    db.flush()
