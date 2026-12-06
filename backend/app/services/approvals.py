"""Human approval queue. AI output only becomes business state through `decide(..., 'approve')`."""

from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.errors import Conflict, ValidationFailed
from app.models.platform import Approval
from app.services import audit

Handler = Callable[[Session, Approval], None]
HANDLERS: dict[str, Handler] = {}


def approval_handler(action_type: str):
    def deco(fn: Handler) -> Handler:
        HANDLERS[action_type] = fn
        return fn

    return deco


def create_approval(
    db: Session, *, tenant_id: str, user_id: str, workspace: str, action_type: str, title: str,
    proposed: dict, original_input: dict, evidence: list, rationale: str, sources: list,
    target_type: str | None = None, target_id: str | None = None, run_id: str | None = None, is_demo: bool = False,
) -> Approval:
    appr = Approval(
        tenant_id=tenant_id, workspace=workspace, action_type=action_type, title=title[:300], proposed=proposed,
        original_input=original_input, evidence=evidence, rationale=rationale, sources=sources, target_type=target_type,
        target_id=target_id, run_id=run_id, created_by=user_id, is_demo_generated=is_demo,
    )
    db.add(appr)
    db.flush()
    audit.record(db, tenant_id=tenant_id, user_id=user_id, action="approval.requested", entity_type="approval", entity_id=appr.id, detail={"action_type": action_type})
    return appr


def edit(db: Session, appr: Approval, reviewer_id: str, proposed: dict) -> Approval:
    if appr.status not in ("pending", "changes_requested"):
        raise Conflict("This approval has already been decided")
    appr.proposed = proposed
    appr.status = "pending"
    audit.record(db, tenant_id=appr.tenant_id, user_id=reviewer_id, action="approval.edited", entity_type="approval", entity_id=appr.id)
    return appr


def decide(db: Session, appr: Approval, reviewer_id: str, decision: str, comment: str | None) -> Approval:
    if appr.status not in ("pending", "changes_requested"):
        raise Conflict("This approval has already been decided")
    if decision in ("reject", "request_changes") and not (comment or "").strip():
        raise ValidationFailed("A comment is required when rejecting or requesting changes")
    if decision == "approve":
        handler = HANDLERS.get(appr.action_type)
        if handler is None:
            raise ValidationFailed(f"No handler registered for {appr.action_type}")
        handler(db, appr)  # internal state change only; no external integration is ever called here
        appr.status = "approved"
    elif decision == "reject":
        appr.status = "rejected"
    elif decision == "request_changes":
        appr.status = "changes_requested"
    else:
        raise ValidationFailed("Unknown decision")
    appr.reviewer_id, appr.reviewed_at, appr.review_comment = reviewer_id, datetime.now(UTC), comment
    audit.record(db, tenant_id=appr.tenant_id, user_id=reviewer_id, action=f"approval.{appr.status}", entity_type="approval", entity_id=appr.id, detail={"action_type": appr.action_type})
    return appr
