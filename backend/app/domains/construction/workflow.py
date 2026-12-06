from datetime import date

from pydantic import Field

from app.ai.providers.mock import mock_handler
from app.ai.workflows.base import AIWorkflow, RunContext, WorkflowOutput
from app.core.errors import ValidationFailed
from app.domains.common import draft_with_approval, get_record
from app.models.platform import Document, Record
from app.services.scope import scoped


class SiteReportOut(WorkflowOutput):
    observed: list[str] = Field(default_factory=list)
    inferred: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    meeting_minutes: str = ""


def schedule_facts(project: Record, today: date) -> dict:
    d = project.data
    overdue, upcoming = [], []
    for m in d.get("milestones", []):
        try:
            due = date.fromisoformat(m["due_date"])
        except (KeyError, ValueError):
            continue
        pct = float(m.get("percent_complete", 0))
        if due < today and pct < 100:
            overdue.append({"name": m["name"], "due_date": m["due_date"], "percent_complete": pct, "days_late": (today - due).days})
        elif 0 <= (due - today).days <= 14 and pct < 100:
            upcoming.append({"name": m["name"], "due_date": m["due_date"], "percent_complete": pct})
    budget = []
    for b in d.get("budget_lines", []):
        planned, actual = float(b.get("planned", 0)), float(b.get("actual", 0))
        budget.append({"name": b["name"], "planned": planned, "actual": actual, "variance": round(actual - planned, 2),
                       "variance_pct": round((actual - planned) / planned * 100, 1) if planned else None})
    return {"overdue_milestones": overdue, "upcoming_milestones": upcoming, "budget_variance": budget}


class DailyReport(AIWorkflow):
    workspace = "construction"
    name = "daily_report"
    prompt_key = "construction.daily_report"
    output_model = SiteReportOut

    def validate_input(self, payload: dict) -> dict:
        if not payload.get("project_id"):
            raise ValidationFailed("Choose a project")
        notes = (payload.get("notes") or payload.get("message") or "").strip()
        if len(notes) < 10:
            raise ValidationFailed("Add the day's site notes (at least a sentence)")
        return {**payload, "notes": notes[:6000]}

    def gather_context(self, rc: RunContext) -> dict:
        today = date.today()
        proj = get_record(rc.db, rc.tenant_id, "construction", "project", rc.payload["project_id"])
        last = rc.db.scalar(scoped(Record, rc.tenant_id).where(Record.workspace == "construction", Record.kind == "site_report", Record.data["project_id"].as_string() == proj.id).order_by(Record.created_at.desc()))
        days_since = (today - last.created_at.date()).days if last else None
        photos = []
        for did in rc.payload.get("document_ids") or []:
            doc = rc.db.scalar(scoped(Document, rc.tenant_id).where(Document.id == did))
            if doc:
                photos.append(doc.filename)
        facts = {"project": proj.title, "date": today.isoformat(), "notes": rc.payload["notes"], "reported_progress_percent": rc.payload.get("progress_percent"),
                 "days_since_last_report": days_since, "missing_update_flag": days_since is None or days_since > 2,
                 "photos_attached": photos,
                 "photo_analysis": "Image analysis is not configured in this build; photos are listed but nothing was inferred from them." if photos else None,
                 **schedule_facts(proj, today)}
        rc.payload["_project_title"] = proj.title
        return facts

    def finalize(self, rc, facts, out: SiteReportOut, sources) -> dict:
        data = {"project_id": rc.payload["project_id"], "date": facts["date"], "report": out.model_dump(), "facts": {k: facts[k] for k in ("overdue_milestones", "budget_variance", "missing_update_flag")}}
        rec, appr = draft_with_approval(
            rc, kind="site_report", title=f"Daily site report — {facts['project']} — {facts['date']}", data=data, proposed=out.model_dump(),
            evidence=[{"type": "overdue_milestones", "items": facts["overdue_milestones"]}, {"type": "budget_variance", "items": facts["budget_variance"]}],
            rationale="Observed items come from the site manager's notes; schedule and budget figures are computed from project records.",
            sources=[], original_input={"notes": facts["notes"]})
        return {"record_id": rec.id, "approval_id": appr.id, "report": out.model_dump(), "schedule": {k: facts[k] for k in ("overdue_milestones", "upcoming_milestones", "budget_variance", "missing_update_flag")}, "photo_analysis": facts["photo_analysis"]}


@mock_handler("construction.daily_report")
def _mock(ctx: dict) -> dict:
    sentences = [s.strip() for s in ctx["notes"].replace("\n", ". ").split(".") if len(s.strip()) > 3]
    low = ctx["notes"].lower()
    qs = []
    if "deliver" not in low:
        qs.append("Were any material deliveries received today?")
    if "safety" not in low:
        qs.append("Were there any safety observations or incidents to record?")
    if ctx.get("photo_analysis"):
        qs.append("Please describe what the attached photo shows; image analysis is not available here.")
    inferred = [f"Progress reported by the site manager: {ctx['reported_progress_percent']}% (not verified)."] if ctx.get("reported_progress_percent") is not None else []
    risks = [f"Milestone '{m['name']}' is {m['days_late']} days past its due date." for m in ctx.get("overdue_milestones", [])]
    risks += [f"Budget line '{b['name']}' is {b['variance_pct']}% over plan." for b in ctx.get("budget_variance", []) if (b["variance_pct"] or 0) > 5]
    return {"summary": f"Draft daily report for {ctx['project']} on {ctx['date']} with {len(sentences)} observations from notes.",
            "evidence_status": "partial", "questions": qs, "cited_source_ids": [], "observed": sentences, "inferred": inferred, "risks": risks,
            "meeting_minutes": "Draft minutes: " + "; ".join(sentences[:3])}
