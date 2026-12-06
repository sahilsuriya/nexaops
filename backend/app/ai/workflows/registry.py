from app.ai.workflows.base import AIWorkflow
from app.ai.workflows.generic import AskWorkflow
from app.core.errors import NotFound
from app.domains.agriculture.workflow import SoilReport
from app.domains.construction.workflow import DailyReport
from app.domains.government.workflow import BuildChecklist
from app.domains.insurance.workflow import ClaimReview
from app.domains.legal.workflow import Chronology
from app.domains.manufacturing.workflow import ShiftSummary
from app.domains.registry import WORKSPACES
from app.domains.wholesale.workflow import CreateOrderDraft

_ALL: list[AIWorkflow] = [CreateOrderDraft(), DailyReport(), Chronology(), SoilReport(), ClaimReview(), BuildChecklist(), ShiftSummary(), *[AskWorkflow(w) for w in WORKSPACES]]
_BY_KEY = {(w.workspace, w.name): w for w in _ALL}


def get_workflow(workspace: str, name: str) -> AIWorkflow:
    wf = _BY_KEY.get((workspace, name))
    if wf is None:
        raise NotFound(f"Workflow '{name}' does not exist in {workspace}")
    return wf


def list_workflows(workspace: str) -> list[str]:
    return [n for (w, n) in _BY_KEY if w == workspace]
