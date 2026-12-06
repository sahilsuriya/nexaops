from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.providers.registry import describe, provider_for_tenant
from app.ai.workflows.base import execute
from app.ai.workflows.registry import get_workflow, list_workflows
from app.api.deps import Ctx, ensure_workspace, require
from app.core.errors import NotFound, ValidationFailed
from app.db.session import get_db
from app.domains.registry import AI_NOTICE, WORKSPACES
from app.models.platform import AIRun, Conversation, Message
from app.schemas.common import ok, paged
from app.services import audit
from app.services.scope import get_scoped, page_params, scoped

router = APIRouter(tags=["ai"])


class RunIn(BaseModel):
    workflow: str | None = None
    input: dict = Field(default_factory=dict)
    conversation_id: str | None = None


class FeedbackIn(BaseModel):
    rating: str = Field(pattern="^(helpful|not_helpful)$")
    note: str | None = Field(default=None, max_length=1000)


def run_out(r: AIRun, full: bool = False) -> dict:
    d = {"id": r.id, "workspace": r.workspace, "workflow": r.workflow, "status": r.status, "provider": r.provider, "model": r.model, "is_mock": r.is_mock, "duration_ms": r.duration_ms,
         "prompt_tokens": r.prompt_tokens, "completion_tokens": r.completion_tokens, "error": r.error, "feedback": r.feedback, "created_at": r.created_at, "approval_id": r.approval_id}
    if full:
        d.update(input=r.input, output=r.output, feedback_note=r.feedback_note, prompt_version=r.prompt_version)
    return d


@router.get("/ai/workspaces/{workspace_key}/workflows")
def workflows(workspace_key: str, ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    ensure_workspace(ctx, workspace_key)
    return ok({"workflows": list_workflows(workspace_key), "provider": describe(provider_for_tenant(db, ctx.tenant_id)), "limits": WORKSPACES[workspace_key]["limits"], "notice": AI_NOTICE})


@router.post("/ai/workspaces/{workspace_key}/run")
def run(workspace_key: str, body: RunIn, idempotency_key: str | None = Header(default=None, max_length=80), ctx: Ctx = Depends(require("run_ai")), db: Session = Depends(get_db)):
    ensure_workspace(ctx, workspace_key)
    wf = get_workflow(workspace_key, body.workflow or list_workflows(workspace_key)[0])
    if body.conversation_id:
        conv = get_scoped(db, Conversation, body.conversation_id, ctx.tenant_id)
        db.add(Message(tenant_id=ctx.tenant_id, conversation_id=conv.id, role="user", content=str(body.input.get("message") or body.input.get("question") or body.input.get("notes") or "")[:4000], payload={"input_keys": list(body.input)}))
    result = execute(db, wf, tenant_id=ctx.tenant_id, user_id=ctx.user.id, payload=dict(body.input), provider=provider_for_tenant(db, ctx.tenant_id),
                     idempotency_key=idempotency_key, conversation_id=body.conversation_id)
    return ok(result)


@router.get("/ai/runs")
def runs(page: int = 1, page_size: int = 25, workspace: str | None = None, status: str | None = None, ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    stmt = scoped(AIRun, ctx.tenant_id).where(AIRun.workspace.in_(ctx.allowed_workspaces()))
    if workspace:
        stmt = stmt.where(AIRun.workspace == workspace)
    if status:
        stmt = stmt.where(AIRun.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    off, size = page_params(page, page_size)
    return paged([run_out(r) for r in db.scalars(stmt.order_by(AIRun.created_at.desc()).offset(off).limit(size))], total or 0, page, size)


@router.get("/ai/runs/{run_id}")
def run_detail(run_id: str, ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    r = get_scoped(db, AIRun, run_id, ctx.tenant_id)
    ensure_workspace(ctx, r.workspace)
    return ok(run_out(r, full=True))


@router.post("/ai/runs/{run_id}/feedback")
def feedback(run_id: str, body: FeedbackIn, ctx: Ctx = Depends(require("run_ai")), db: Session = Depends(get_db)):
    r = get_scoped(db, AIRun, run_id, ctx.tenant_id)
    r.feedback, r.feedback_note = body.rating, body.note
    audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="ai.feedback", entity_type="ai_run", entity_id=r.id, detail={"rating": body.rating})
    db.commit()
    return ok(run_out(r))


class ConvIn(BaseModel):
    workspace: str
    title: str = Field(min_length=1, max_length=200)
    linked_record_id: str | None = None


class MsgIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


@router.get("/conversations")
def conversations(workspace: str | None = None, ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    stmt = scoped(Conversation, ctx.tenant_id).where(Conversation.user_id == ctx.user.id)
    if workspace:
        stmt = stmt.where(Conversation.workspace == workspace)
    return ok([{"id": c.id, "workspace": c.workspace, "title": c.title, "linked_record_id": c.linked_record_id, "created_at": c.created_at} for c in db.scalars(stmt.order_by(Conversation.created_at.desc()).limit(50))])


@router.post("/conversations", status_code=201)
def create_conversation(body: ConvIn, ctx: Ctx = Depends(require("run_ai")), db: Session = Depends(get_db)):
    ensure_workspace(ctx, body.workspace)
    c = Conversation(tenant_id=ctx.tenant_id, workspace=body.workspace, title=body.title, user_id=ctx.user.id, linked_record_id=body.linked_record_id)
    db.add(c)
    db.commit()
    return ok({"id": c.id, "title": c.title})


def _own_conv(db: Session, ctx: Ctx, cid: str) -> Conversation:
    c = get_scoped(db, Conversation, cid, ctx.tenant_id)
    if c.user_id != ctx.user.id and not ctx.can("view_audit"):
        raise NotFound("Conversation not found")
    return c


@router.get("/conversations/{conversation_id}/messages")
def messages(conversation_id: str, ctx: Ctx = Depends(require("read")), db: Session = Depends(get_db)):
    _own_conv(db, ctx, conversation_id)
    rows = db.scalars(scoped(Message, ctx.tenant_id).where(Message.conversation_id == conversation_id).order_by(Message.created_at))
    return ok([{"id": m.id, "role": m.role, "content": m.content, "payload": m.payload, "created_at": m.created_at} for m in rows])


@router.post("/conversations/{conversation_id}/messages", status_code=201)
def add_message(conversation_id: str, body: MsgIn, ctx: Ctx = Depends(require("run_ai")), db: Session = Depends(get_db)):
    c = _own_conv(db, ctx, conversation_id)
    if c.user_id != ctx.user.id:
        raise ValidationFailed("Only the conversation owner can add messages")
    m = Message(tenant_id=ctx.tenant_id, conversation_id=c.id, role="user", content=body.content)
    db.add(m)
    db.commit()
    return ok({"id": m.id})
