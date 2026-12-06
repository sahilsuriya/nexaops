"""AIWorkflow interface and the shared runner.

Pipeline: validate input -> gather tenant-scoped facts (deterministic) -> retrieve sources -> call model
-> validate JSON (one retry) -> safety checks -> persist run. Workflows turn results into drafts + approvals.
"""

import json
import logging
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.prompts.templates import get_prompt
from app.ai.providers.base import LLMError, LLMProvider
from app.ai.retrieval.local import Citation, get_retriever
from app.ai.safety.guards import apply_output_safety, wrap_sources
from app.core.errors import AppError, ValidationFailed
from app.domains.registry import AI_NOTICE
from app.models.platform import AIRun, Message
from app.services import audit

log = logging.getLogger("ai.runs")


class WorkflowOutput(BaseModel):
    summary: str
    evidence_status: Literal["supported", "partial", "insufficient"] = "partial"
    questions: list[str] = Field(default_factory=list)
    cited_source_ids: list[str] = Field(default_factory=list)


class WorkflowFailed(AppError):
    status_code = 502
    code = "ai_workflow_failed"


class NeedsClarification(Exception):
    """Raised by deterministic steps when input is ambiguous; returns questions instead of a draft."""

    def __init__(self, questions: list[str], facts: dict | None = None):
        self.questions, self.facts = questions, facts or {}


@dataclass
class RunContext:
    db: Session
    tenant_id: str
    user_id: str
    workspace: str
    payload: dict
    provider: LLMProvider
    run_id: str = ""
    steps: list[dict] = field(default_factory=list)

    def step(self, name: str, status: str = "done", detail: str = "") -> None:
        self.steps.append({"step": name, "status": status, "detail": detail})


def parse_json(text: str) -> dict:
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    data = json.loads(t)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


class AIWorkflow(ABC):
    workspace: str
    name: str
    prompt_key: str
    output_model: type[WorkflowOutput] = WorkflowOutput

    @property
    def task(self) -> str:
        return self.prompt_key

    @abstractmethod
    def validate_input(self, payload: dict) -> dict: ...

    def gather_context(self, rc: RunContext) -> dict:
        return {}

    def retrieval_query(self, rc: RunContext, facts: dict) -> str | None:
        return None

    def retrieve(self, rc: RunContext, facts: dict) -> list[Citation]:
        q = self.retrieval_query(rc, facts)
        if not q:
            return []
        return get_retriever().search(rc.db, rc.tenant_id, q, workspaces=[self.workspace], document_ids=rc.payload.get("document_ids") or None)

    def short_circuit(self, rc: RunContext, facts: dict, sources: list[Citation]) -> dict | None:
        """Return a raw output dict to skip the model call (e.g. nothing to analyse)."""
        return None

    def user_message(self, facts: dict, sources_block: str) -> str:
        return f"FACTS:\n{json.dumps(facts, default=str)[:12000]}\n\nSOURCES:\n{sources_block or '(none)'}"

    def model_context(self, facts: dict, sources: list[Citation]) -> dict:
        return {**facts, "sources": [s.dict() for s in sources]}

    @abstractmethod
    def finalize(self, rc: RunContext, facts: dict, out: WorkflowOutput, sources: list[Citation]) -> dict:
        """Persist drafts/approvals and return the structured result for the client."""


def _call_model(rc: RunContext, wf: AIWorkflow, facts: dict, sources: list[Citation]) -> tuple[WorkflowOutput, dict, str]:
    system, version = get_prompt(wf.prompt_key)
    block, inj_flags = wrap_sources([s.dict() for s in sources])
    user = wf.user_message(facts, block)
    ctx = wf.model_context(facts, sources)
    last_err = ""
    for attempt in (1, 2):
        prompt = user if attempt == 1 else user + f"\n\nYour previous reply was invalid ({last_err}). Return ONLY a valid JSON object."
        result = rc.provider.complete(system, prompt, task=wf.task, context=ctx)
        rc.tokens = (getattr(rc, "tokens", (0, 0))[0] + (result.prompt_tokens or 0), getattr(rc, "tokens", (0, 0))[1] + (result.completion_tokens or 0))  # type: ignore[attr-defined]
        try:
            return wf.output_model.model_validate(parse_json(result.text)), {"injection_flags": inj_flags}, version
        except (ValueError, ValidationError) as exc:
            last_err = type(exc).__name__
    raise WorkflowFailed("The model returned malformed output twice. Nothing was saved; try again.")


def execute(db: Session, wf: AIWorkflow, *, tenant_id: str, user_id: str, payload: dict, provider: LLMProvider,
            idempotency_key: str | None = None, conversation_id: str | None = None) -> dict:
    if idempotency_key:
        prior = db.scalar(select(AIRun).where(AIRun.tenant_id == tenant_id, AIRun.idempotency_key == idempotency_key))
        if prior:
            return {**prior.output, "run_id": prior.id, "idempotent_replay": True}

    run = AIRun(tenant_id=tenant_id, workspace=wf.workspace, workflow=wf.name, user_id=user_id, status="running",
                provider=provider.name, model=provider.model, is_mock=provider.is_mock, idempotency_key=idempotency_key,
                conversation_id=conversation_id, input={k: v for k, v in payload.items() if k != "file_text"})
    db.add(run)
    db.flush()
    rc = RunContext(db, tenant_id, user_id, wf.workspace, payload, provider, run.id)
    started = time.perf_counter()
    try:
        payload = wf.validate_input(payload)
        rc.payload = payload
        rc.step("validate_input")
        try:
            facts = wf.gather_context(rc)
            rc.step("gather_context", detail="deterministic, tenant-scoped")
        except NeedsClarification as nc:
            rc.step("gather_context", "needs_input")
            result = {"status": "needs_clarification", "questions": nc.questions, "facts": nc.facts}
            return _finish(db, run, rc, started, result, conversation_id, wf, status="succeeded")
        sources = wf.retrieve(rc, facts)
        rc.step("retrieve_sources", detail=f"{len(sources)} passages")
        raw = wf.short_circuit(rc, facts, sources)
        flags: dict = {"injection_flags": []}
        version = None
        if raw is not None:
            out = wf.output_model.model_validate(raw)
            rc.step("call_model", "skipped", "no model call needed")
        else:
            out, flags, version = _call_model(rc, wf, facts, sources)
            rc.step("call_model", detail=f"{provider.name}/{provider.model}")
        run.prompt_version = version
        known = {s.source_id for s in sources}
        out.cited_source_ids = [i for i in out.cited_source_ids if i in known]  # drop invented citations
        safe, safety_flags = apply_output_safety(wf.workspace, out.model_dump())
        out = wf.output_model.model_validate(safe)
        rc.step("safety_checks", detail=", ".join(safety_flags + flags["injection_flags"]) or "clean")
        result = wf.finalize(rc, facts, out, sources)
        rc.step("persist")
        result.update(
            status=result.get("status", "completed"), notice=AI_NOTICE, is_demo_generated=provider.is_mock,
            evidence_status=out.evidence_status,
            safety_flags=safety_flags, injection_flags=flags["injection_flags"],
            citations=[s.dict() for s in sources if s.source_id in set(out.cited_source_ids)] or [s.dict() for s in sources[:3]],
        )
        return _finish(db, run, rc, started, result, conversation_id, wf, status="succeeded")
    except (AppError, LLMError, ValidationError) as exc:
        msg = exc.message if isinstance(exc, AppError) else (str(exc) if isinstance(exc, LLMError) else "Output failed validation")
        run.status, run.error = "failed", msg[:500]
        run.duration_ms = int((time.perf_counter() - started) * 1000)
        run.output = {"steps": rc.steps}
        audit.record(db, tenant_id=tenant_id, user_id=user_id, action="ai.run_failed", entity_type="ai_run", entity_id=run.id, detail={"workflow": wf.name})
        db.commit()
        log.info("ai run failed", extra={"fields": {"provider": provider.name, "model": provider.model, "workflow": wf.name, "error": type(exc).__name__}})
        if isinstance(exc, ValidationFailed):
            raise
        raise WorkflowFailed(msg) if not isinstance(exc, WorkflowFailed) else exc


def _finish(db: Session, run: AIRun, rc: RunContext, started: float, result: dict, conversation_id: str | None,
            wf: AIWorkflow, status: str) -> dict:
    run.status = status
    run.duration_ms = int((time.perf_counter() - started) * 1000)
    tokens = getattr(rc, "tokens", (None, None))
    run.prompt_tokens, run.completion_tokens = tokens if tokens[0] is not None else (None, None)
    result["steps"] = rc.steps
    result["run_id"] = run.id
    result["provider"] = {"name": run.provider, "model": run.model, "is_mock": run.is_mock}
    run.output = result
    if result.get("approval_id"):
        run.approval_id = result["approval_id"]
    if conversation_id:
        db.add(Message(tenant_id=run.tenant_id, conversation_id=conversation_id, role="assistant",
                       content=result.get("summary") or "; ".join(result.get("questions", [])), payload={"run_id": run.id}))
    audit.record(db, tenant_id=run.tenant_id, user_id=run.user_id, action="ai.run", entity_type="ai_run", entity_id=run.id,
                 detail={"workflow": wf.name, "provider": run.provider, "model": run.model, "duration_ms": run.duration_ms})
    db.commit()
    log.info("ai run", extra={"fields": {"provider": run.provider, "model": run.model, "workflow": wf.name, "duration_ms": run.duration_ms,
                                         "prompt_tokens": run.prompt_tokens, "completion_tokens": run.completion_tokens}})
    return result
