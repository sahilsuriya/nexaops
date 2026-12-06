"""Static catalogue of workspaces: copy, disclaimers and per-workspace tool allowlists."""

AI_NOTICE = "AI-generated — verify before acting."

WORKSPACES: dict[str, dict] = {
    "wholesale": {
        "name": "Wholesale Business Agent",
        "description": "Orders, quotations, inventory, receivables and reorder suggestions.",
        "limits": "Drafts orders and quotations only. Nothing is confirmed, invoiced or purchased without approval.",
        "tools": ["lookup_customer", "lookup_product", "lookup_price", "check_stock", "compute_totals"],
    },
    "construction": {
        "name": "Construction Project Agent",
        "description": "Site reports, schedule variance, materials, budget and issue tracking.",
        "limits": "Advisory only. No structural-safety or engineering certification claims.",
        "tools": ["read_project", "compare_schedule", "search_documents"],
    },
    "legal": {
        "name": "Legal Case Assistant",
        "description": "Matter organisation, source-linked chronologies and document comparison.",
        "limits": "Research assistance and organisation only. Drafts need lawyer review; sources are tenant-uploaded.",
        "tools": ["search_documents", "extract_dates", "compare_documents"],
    },
    "agriculture": {
        "name": "Agriculture Advisory Assistant",
        "description": "Farm records and plain-language explanations of soil reports.",
        "limits": "Informational only. No pesticide or fertiliser dosages; confirm with a local agronomist.",
        "tools": ["search_documents", "extract_soil_values"],
    },
    "insurance": {
        "name": "Insurance Claims Review Assistant",
        "description": "Evidence checklists, discrepancy flags and policy clause lookups.",
        "limits": "Never approves, rejects or settles a claim. Final decisions stay with authorised staff.",
        "tools": ["search_documents", "classify_documents", "check_dates", "check_duplicates"],
    },
    "government": {
        "name": "Government Documentation Assistant",
        "description": "Source-linked requirement checklists and application preparation.",
        "limits": "Does not file or submit anything. Uses a date-stamped knowledge base only.",
        "tools": ["read_process", "evaluate_rules", "classify_documents"],
    },
    "manufacturing": {
        "name": "Manufacturing Operations Assistant",
        "description": "Production, downtime and quality summaries with transparent baselines.",
        "limits": "Read-only analysis. No machine connection or control. Work orders are drafts.",
        "tools": ["read_import", "compute_stats"],
    },
}


def workspace_keys() -> list[str]:
    return list(WORKSPACES)
