"""Record kinds per workspace: URL aliases and required fields (validated in the service layer)."""

KINDS: dict[str, dict[str, dict]] = {
    "construction": {
        "project": {"alias": "projects", "required": ["name"]},
        "site_report": {"alias": "reports", "required": []},
        "issue": {"alias": "issues", "required": ["title"]},
        "material_request": {"alias": "materials", "required": ["item", "quantity"]},
    },
    "legal": {
        "matter": {"alias": "matters", "required": ["title"]},
        "chronology": {"alias": "timelines", "required": []},
        "task": {"alias": "tasks", "required": ["title"]},
    },
    "agriculture": {
        "farm": {"alias": "farms", "required": ["name", "region"]},
        "soil_report": {"alias": "soil-reports", "required": []},
        "observation": {"alias": "observations", "required": ["farm_id", "note"]},
        "crop_cycle": {"alias": "crop-cycles", "required": ["farm_id", "crop"]},
    },
    "insurance": {
        "claim": {"alias": "claims", "required": ["claim_ref"]},
        "claim_review": {"alias": "claim-reviews", "required": []},
        "policy": {"alias": "policies", "required": ["policy_number"]},
    },
    "government": {
        "process": {"alias": "processes", "required": ["summary", "required_documents", "source"]},
        "checklist": {"alias": "checklists", "required": []},
    },
    "manufacturing": {
        "production_import": {"alias": "imports", "required": []},
        "shift_summary": {"alias": "summaries", "required": []},
        "work_order": {"alias": "work-orders", "required": ["title"]},
        "machine": {"alias": "machines", "required": ["name"]},
    },
    "wholesale": {"supplier": {"alias": "suppliers", "required": ["name"]}},
}

# AI-produced kinds are created by workflows and approved via the approval queue, never created directly.
AI_ONLY = {"site_report", "chronology", "claim_review", "shift_summary", "checklist", "production_import"}
STATUSES = {"draft", "active", "approved", "closed", "archived"}


def alias_to_kind(workspace: str, alias: str) -> str | None:
    for kind, spec in KINDS.get(workspace, {}).items():
        if spec["alias"] == alias:
            return kind
    return None
