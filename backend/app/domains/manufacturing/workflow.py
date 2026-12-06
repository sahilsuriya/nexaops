from pydantic import Field

from app.ai.providers.mock import mock_handler
from app.ai.workflows.base import AIWorkflow, RunContext, WorkflowOutput
from app.core.errors import ValidationFailed
from app.domains.common import draft_with_approval, get_record
from app.domains.manufacturing.analytics import analyse

_MECH = ("mechanical", "bearing", "motor", "jam", "breakdown", "belt", "gearbox", "conveyor", "pump")


class ShiftOut(WorkflowOutput):
    observations: list[str] = Field(default_factory=list)
    data_quality_notes: list[str] = Field(default_factory=list)
    maintenance_suggestions: list[str] = Field(default_factory=list)


class ShiftSummary(AIWorkflow):
    workspace = "manufacturing"
    name = "shift_summary"
    prompt_key = "manufacturing.shift_summary"
    output_model = ShiftOut

    def validate_input(self, payload: dict) -> dict:
        if not payload.get("import_id"):
            raise ValidationFailed("Choose an imported production log")
        return payload

    def gather_context(self, rc: RunContext) -> dict:
        imp = get_record(rc.db, rc.tenant_id, "manufacturing", "production_import", rc.payload["import_id"])
        facts = analyse(imp.data["rows"])
        facts["import_title"] = imp.title
        return facts

    def finalize(self, rc, facts, out: ShiftOut, sources) -> dict:
        content = {"performance": facts["performance"], "downtime_by_reason": facts["downtime_by_reason"], "defect_types": facts["defect_types"], "anomalies": facts["anomalies"],
                   "observations": out.observations, "data_quality_notes": out.data_quality_notes, "summary": out.summary, "method": facts["method"]}
        rec, appr = draft_with_approval(rc, kind="shift_summary", title=f"Shift summary — {facts['import_title']}", data=content, proposed=content,
                                        evidence=[{"type": "downtime", **d} for d in facts["downtime_by_reason"][:5]] + [{"type": "anomaly", **a} for a in facts["anomalies"][:5]], sources=[],
                                        rationale="All figures are computed from the uploaded rows; the model only wrote the narrative.")
        wo_ids = []
        top = next((d for d in facts["downtime_by_reason"] if any(k in d["reason"] for k in _MECH) and d["minutes"] >= 30), None)
        if top:
            wo = {"title": f"Inspect equipment — recurring downtime: {top['reason']}", "reason": f"{top['minutes']:.0f} minutes of downtime recorded for '{top['reason']}' in {facts['import_title']}.", "priority": "to be set by maintenance lead", "status_note": "DRAFT — advisory; qualified maintenance staff decide"}
            wrec, wappr = draft_with_approval(rc, kind="work_order", title=wo["title"], data=wo, proposed=wo, evidence=[{"type": "downtime", **top}], sources=[], rationale="Rule: a mechanical downtime reason totals 30 minutes or more.")
            wo_ids.append({"record_id": wrec.id, "approval_id": wappr.id, "title": wo["title"]})
        return {"record_id": rec.id, "approval_id": appr.id, "performance": facts["performance"], "downtime_by_reason": facts["downtime_by_reason"], "defects_by_line": facts["defects_by_line"],
                "defect_types": facts["defect_types"], "anomalies": facts["anomalies"], "data_quality_issues": facts["data_quality_issues"], "observations": out.observations,
                "data_quality_notes": out.data_quality_notes, "maintenance_suggestions": out.maintenance_suggestions, "draft_work_orders": wo_ids, "summary": out.summary,
                "questions": out.questions, "method": facts["method"]}


@mock_handler("manufacturing.shift_summary")
def _mock(ctx: dict) -> dict:
    perf = ctx["performance"]
    units, target = sum(p["units"] for p in perf), sum(p["target"] for p in perf)
    obs = [f"Overall output {units:.0f} vs target {target:.0f} ({units / target * 100:.1f}%)." if target else "No target data."]
    if ctx["downtime_by_reason"]:
        d = ctx["downtime_by_reason"][0]
        obs.append(f"Largest downtime reason: {d['reason']} ({d['minutes']:.0f} min).")
    obs += [f"{a['line']} on {a['date']} ({a['shift']}) attainment {a['attainment_pct']}% is unusual vs its baseline (z={a['z_score']})." for a in ctx["anomalies"][:3]]
    dq = [f"Row {i['row']}: {i['issue']}" for i in ctx["data_quality_issues"][:5]]
    return {"summary": f"Summary of {ctx['rows_analysed']} of {ctx['rows_total']} rows: overall attainment {units / target * 100:.1f}%." if target else "No analysable rows.",
            "evidence_status": "supported" if target else "insufficient", "questions": [], "cited_source_ids": [], "observations": obs, "data_quality_notes": dq,
            "maintenance_suggestions": [f"Consider an inspection review for '{ctx['downtime_by_reason'][0]['reason']}' events (advisory; maintenance staff decide)."] if ctx["downtime_by_reason"] else []}
