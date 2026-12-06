"""Document Q&A used by every workspace. Refuses to answer without retrieved evidence."""

from app.ai.providers.mock import mock_handler
from app.ai.workflows.base import AIWorkflow, RunContext, WorkflowOutput
from app.core.errors import ValidationFailed
from app.domains.registry import WORKSPACES


class AskWorkflow(AIWorkflow):
    name = "ask"

    def __init__(self, workspace: str):
        self.workspace = workspace
        self.prompt_key = f"{workspace}.ask"

    def validate_input(self, payload: dict) -> dict:
        q = (payload.get("question") or payload.get("message") or "").strip()
        if len(q) < 3:
            raise ValidationFailed("Enter a question")
        return {**payload, "question": q[:2000]}

    def gather_context(self, rc: RunContext) -> dict:
        return {"question": rc.payload["question"]}

    def retrieval_query(self, rc, facts):
        return facts["question"]

    def short_circuit(self, rc, facts, sources):
        if not sources:
            return {"summary": "I don't have enough evidence in the documents uploaded to this workspace to answer that.",
                    "evidence_status": "insufficient", "questions": ["Upload the relevant document, or rephrase the question."]}
        return None

    def finalize(self, rc, facts, out: WorkflowOutput, sources) -> dict:
        return {"answer": out.model_dump()} | out.model_dump()


for _ws in WORKSPACES:

    def _make(ws: str):
        @mock_handler(f"{ws}.ask")
        def _h(ctx: dict) -> dict:
            srcs = ctx.get("sources", [])[:3]
            top = srcs[0]
            return {"summary": f"Closest passage is in {top['filename']} (page {top.get('page')}): \u201c{top['snippet'][:220]}\u201d",
                    "evidence_status": "partial", "questions": [], "cited_source_ids": [s["source_id"] for s in srcs]}

    _make(_ws)
