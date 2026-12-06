"""Workspaces, audit log, analytics, provider settings, export/retention and health."""

import os
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.ai.providers.registry import SUPPORTED, build_provider, describe, provider_for_tenant
from app.api.deps import Ctx, ensure_workspace, get_ctx, require
from app.core.config import get_settings
from app.core.errors import ValidationFailed
from app.db.session import get_db
from app.domains.registry import AI_NOTICE, WORKSPACES
from app.models.platform import AIRun, Approval, AuditLog, Document, ProviderSetting, Record
from app.schemas.common import ok, paged
from app.services import audit
from app.services import documents as docs
from app.services.scope import page_params, scoped

router = APIRouter(tags=["platform"])


@router.get("/workspaces")
def workspaces(ctx: Ctx = Depends(get_ctx), db: Session = Depends(get_db)):
    allowed = set(ctx.allowed_workspaces())
    since = datetime.now(UTC) - timedelta(days=7)
    runs = dict(db.execute(select(AIRun.workspace, func.count()).where(AIRun.tenant_id == ctx.tenant_id, AIRun.created_at >= since).group_by(AIRun.workspace)).all())
    pending = dict(db.execute(select(Approval.workspace, func.count()).where(Approval.tenant_id == ctx.tenant_id, Approval.status == "pending").group_by(Approval.workspace)).all())
    return ok([{"key": k, "name": v["name"], "description": v["description"], "limits": v["limits"], "enabled": k in allowed, "runs_7d": runs.get(k, 0), "pending_approvals": pending.get(k, 0)} for k, v in WORKSPACES.items()
               if k in (ctx.tenant.enabled_workspaces or [])])


@router.get("/workspaces/{workspace_key}/settings")
def get_ws_settings(workspace_key: str, ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    ensure_workspace(ctx, workspace_key)
    rec = db.scalar(scoped(Record, ctx.tenant_id).where(Record.workspace == workspace_key, Record.kind == "settings"))
    return ok({"workspace": workspace_key, **WORKSPACES[workspace_key], "settings": rec.data if rec else {}})


@router.put("/workspaces/{workspace_key}/settings")
def put_ws_settings(workspace_key: str, body: dict, ctx: Ctx = Depends(require("manage_settings")), db: Session = Depends(get_db)):
    ensure_workspace(ctx, workspace_key)
    rec = db.scalar(scoped(Record, ctx.tenant_id).where(Record.workspace == workspace_key, Record.kind == "settings"))
    if rec:
        rec.data = body
    else:
        db.add(Record(tenant_id=ctx.tenant_id, workspace=workspace_key, kind="settings", title="Workspace settings", data=body, created_by=ctx.user.id))
    audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="workspace.settings_changed", detail={"workspace": workspace_key})
    db.commit()
    return ok(body)


@router.get("/audit-logs")
def audit_logs(page: int = 1, page_size: int = 50, action: str | None = None, ctx: Ctx = Depends(require("view_audit")), db: Session = Depends(get_db)):
    stmt = scoped(AuditLog, ctx.tenant_id)
    if action:
        stmt = stmt.where(AuditLog.action.like(f"{action}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    off, size = page_params(page, page_size)
    rows = db.scalars(stmt.order_by(AuditLog.created_at.desc()).offset(off).limit(size))
    return paged([{"id": a.id, "action": a.action, "user_id": a.user_id, "entity_type": a.entity_type, "entity_id": a.entity_id, "detail": a.detail, "request_id": a.request_id, "created_at": a.created_at} for a in rows], total or 0, page, size)


@router.get("/analytics/overview")
def overview(ctx: Ctx = Depends(require("view_reports")), db: Session = Depends(get_db)):
    t = ctx.tenant_id
    allowed = ctx.allowed_workspaces()
    since = datetime.now(UTC) - timedelta(days=14)
    runs_by_ws = db.execute(select(AIRun.workspace, AIRun.status, func.count()).where(AIRun.tenant_id == t, AIRun.workspace.in_(allowed)).group_by(AIRun.workspace, AIRun.status)).all()
    daily = db.execute(select(func.date(AIRun.created_at), func.count()).where(AIRun.tenant_id == t, AIRun.created_at >= since).group_by(func.date(AIRun.created_at)).order_by(func.date(AIRun.created_at))).all()
    tot_runs = db.scalar(select(func.count()).where(AIRun.tenant_id == t)) or 0
    failed = db.scalar(select(func.count()).where(AIRun.tenant_id == t, AIRun.status == "failed")) or 0
    avg_ms = db.scalar(select(func.avg(AIRun.duration_ms)).where(AIRun.tenant_id == t, AIRun.status == "succeeded"))
    tokens = db.execute(select(func.coalesce(func.sum(AIRun.prompt_tokens), 0), func.coalesce(func.sum(AIRun.completion_tokens), 0)).where(AIRun.tenant_id == t)).one()
    appr = dict(db.execute(select(Approval.status, func.count()).where(Approval.tenant_id == t).group_by(Approval.status)).all())
    doc_status = dict(db.execute(select(Document.status, func.count()).where(Document.tenant_id == t).group_by(Document.status)).all())
    recent_runs = db.scalars(scoped(AIRun, t).where(AIRun.workspace.in_(allowed)).order_by(AIRun.created_at.desc()).limit(6))
    recent_audit = db.scalars(scoped(AuditLog, t).order_by(AuditLog.created_at.desc()).limit(8)) if ctx.can("view_audit") else []
    pending = db.scalars(scoped(Approval, t).where(Approval.status == "pending", Approval.workspace.in_(allowed)).order_by(Approval.created_at.desc()).limit(5))
    return ok({
        "kpis": {"ai_runs": tot_runs, "failed_runs": failed, "avg_latency_ms": round(avg_ms or 0), "prompt_tokens": tokens[0], "completion_tokens": tokens[1], "pending_approvals": appr.get("pending", 0),
                 "documents": sum(doc_status.values()), "documents_failed": doc_status.get("failed", 0)},
        "runs_by_workspace": [{"workspace": w, "status": s, "count": c} for w, s, c in runs_by_ws], "runs_per_day": [{"date": str(d), "count": c} for d, c in daily],
        "approvals_by_status": appr, "documents_by_status": doc_status,
        "recent_runs": [{"id": r.id, "workspace": r.workspace, "workflow": r.workflow, "status": r.status, "is_mock": r.is_mock, "duration_ms": r.duration_ms, "created_at": r.created_at} for r in recent_runs],
        "pending_approvals": [{"id": a.id, "workspace": a.workspace, "title": a.title, "created_at": a.created_at} for a in pending],
        "recent_activity": [{"action": a.action, "entity_type": a.entity_type, "created_at": a.created_at} for a in recent_audit], "notice": AI_NOTICE})


class ProviderIn(BaseModel):
    provider: str
    model: str = Field(min_length=1, max_length=120)
    endpoint: str | None = Field(default=None, max_length=300)
    secret_ref: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9_]{2,60}$", description="Name of an environment variable holding the API key")


def _prov(row: ProviderSetting | None, db: Session, ctx: Ctx) -> dict:
    cur = describe(provider_for_tenant(db, ctx.tenant_id))
    base = {"supported": list(SUPPORTED), "effective": cur}
    if not row:
        return {**base, "configured": None}
    # The secret itself is never stored or returned; only whether the referenced env var is set.
    return {**base, "configured": {"provider": row.provider, "model": row.model, "endpoint": row.endpoint, "secret_ref": row.secret_ref, "secret_present": bool(row.secret_ref and os.environ.get(row.secret_ref))}}


@router.get("/settings/provider")
def get_provider(ctx: Ctx = Depends(require("manage_settings")), db: Session = Depends(get_db)):
    return ok(_prov(db.scalar(scoped(ProviderSetting, ctx.tenant_id)), db, ctx))


@router.put("/settings/provider")
def put_provider(body: ProviderIn, ctx: Ctx = Depends(require("manage_settings")), db: Session = Depends(get_db)):
    if body.provider not in SUPPORTED:
        raise ValidationFailed("Unsupported provider")
    row = db.scalar(scoped(ProviderSetting, ctx.tenant_id))
    if row:
        row.provider, row.model, row.endpoint, row.secret_ref = body.provider, body.model, body.endpoint, body.secret_ref
    else:
        row = ProviderSetting(tenant_id=ctx.tenant_id, **body.model_dump())
        db.add(row)
    audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="provider.configured", detail={"provider": body.provider, "model": body.model})
    db.commit()
    return ok(_prov(row, db, ctx))


@router.delete("/settings/provider", status_code=204)
def reset_provider(ctx: Ctx = Depends(require("manage_settings")), db: Session = Depends(get_db)):
    row = db.scalar(scoped(ProviderSetting, ctx.tenant_id))
    if row:
        db.delete(row)
        audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="provider.reset")
        db.commit()


@router.post("/settings/provider/test")
def test_provider(ctx: Ctx = Depends(require("manage_settings")), db: Session = Depends(get_db)):
    prov = provider_for_tenant(db, ctx.tenant_id)
    info = describe(prov)
    if prov.is_mock:
        return ok({**info, "ok": True, "message": "Mock provider is active (no external call made)."})
    if not info["configured"]:
        return ok({**info, "ok": False, "message": "No API key found for this provider."})
    try:
        prov.complete('Reply with the JSON object {"ok": true}.', "ping", task="ping")
        return ok({**info, "ok": True, "message": "Connection succeeded."})
    except Exception as exc:  # message is already credential-free (see providers)
        return ok({**info, "ok": False, "message": str(exc)[:200]})


@router.get("/export")
def export_tenant(ctx: Ctx = Depends(require("export")), db: Session = Depends(get_db)):
    t = ctx.tenant_id
    data = {
        "exported_at": datetime.now(UTC).isoformat(), "tenant": ctx.tenant.name,
        "documents": [{"id": d.id, "filename": d.filename, "workspace": d.workspace, "status": d.status, "checksum": d.checksum} for d in db.scalars(scoped(Document, t))],
        "records": [{"id": r.id, "workspace": r.workspace, "kind": r.kind, "title": r.title, "status": r.status, "data": r.data} for r in db.scalars(scoped(Record, t))],
        "approvals": [{"id": a.id, "title": a.title, "status": a.status, "proposed": a.proposed, "review_comment": a.review_comment} for a in db.scalars(scoped(Approval, t))],
    }
    audit.record(db, tenant_id=t, user_id=ctx.user.id, action="data.exported")
    db.commit()
    return ok(data)


@router.post("/retention/purge-documents")
def purge(body: dict, ctx: Ctx = Depends(require("manage_settings")), db: Session = Depends(get_db)):
    """Retention hook: delete documents (files + chunks) older than N days. Records and audit logs are kept."""
    days = int(body.get("older_than_days", 0))
    if days < 30:
        raise ValidationFailed("older_than_days must be at least 30")
    cutoff = datetime.now(UTC) - timedelta(days=days)
    old = [d.id for d in db.scalars(scoped(Document, ctx.tenant_id).where(Document.created_at < cutoff))]
    for did in old:
        docs.delete_document(db, ctx.tenant_id, ctx.user.id, did)
    db.commit()
    return ok({"deleted": len(old)})


health = APIRouter(prefix="/health", tags=["health"])


@health.get("/live")
def live():
    return {"status": "ok"}


@health.get("/ready")
def ready(db: Session = Depends(get_db)):
    checks: dict[str, dict] = {}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = {"status": "ok"}
    except Exception:
        checks["database"] = {"status": "down"}
    try:
        root = get_settings().storage_dir
        root.mkdir(parents=True, exist_ok=True)
        checks["storage"] = {"status": "ok" if os.access(root, os.W_OK) else "down"}
    except OSError:
        checks["storage"] = {"status": "down"}
    s = get_settings()
    prov = build_provider(s.llm_provider, s)
    # Provider state is informational: it never makes the API unready (mock mode is always healthy).
    checks["ai_provider"] = {"status": "ok" if describe(prov)["configured"] else "not_configured", **describe(prov)}
    checks["redis"] = {"status": "not_used", "note": "MVP uses in-process rate limiting and FastAPI background tasks"}
    checks["worker"] = {"status": "not_used", "note": "document extraction runs as an in-process background task"}
    healthy = all(checks[k]["status"] == "ok" for k in ("database", "storage"))
    return {"status": "ready" if healthy else "degraded", "checks": checks}
