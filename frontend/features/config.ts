// UI configuration per workspace: record lists, create forms and AI workflow inputs. Strings here are UI copy only.
export type FieldSpec = { name: string; label: string; type: "text" | "textarea" | "number" | "select" | "doc" | "docs" | "record" | "kv"; options?: string[]; required?: boolean; workspace?: string; alias?: string; hint?: string };
export type RecordTab = { alias: string; label: string; columns: string[]; create?: FieldSpec[]; aiOnly?: boolean; action?: { label: string; path: (id: string) => string } };
export type WorkflowSpec = { name: string; label: string; help: string; fields: FieldSpec[] };

const ask: WorkflowSpec = { name: "ask", label: "Ask the documents", help: "Answers only from documents uploaded to this workspace, with sources. Says so when there is not enough evidence.", fields: [{ name: "question", label: "Question", type: "textarea", required: true }] };

export const CONFIG: Record<string, { tabs: RecordTab[]; workflows: WorkflowSpec[] }> = {
  wholesale: {
    tabs: [],
    workflows: [
      { name: "create_order_draft", label: "Draft an order", help: "Type or paste an order in English, Hindi or Hinglish. Customer, price and stock are looked up by the application, not guessed by AI.", fields: [{ name: "message", label: "Order request", type: "textarea", required: true, hint: "e.g. Prepare a draft order for 50 bags of premium basmati rice for Rahul at his saved price." }] },
      ask,
    ],
  },
  construction: {
    tabs: [
      { alias: "projects", label: "Projects", columns: ["title", "status"], create: [{ name: "name", label: "Project name", type: "text", required: true }, { name: "location", label: "Location", type: "text" }] },
      { alias: "reports", label: "Site reports", columns: ["title", "status"], aiOnly: true },
      { alias: "issues", label: "Issues", columns: ["title", "status"], create: [{ name: "title", label: "Issue", type: "text", required: true }, { name: "severity", label: "Severity", type: "select", options: ["low", "medium", "high"] }] },
    ],
    workflows: [
      { name: "daily_report", label: "Daily site report", help: "Drafts a report from your notes. Observed facts and inferred progress are kept separate; photos are listed but not analysed in this build.", fields: [{ name: "project_id", label: "Project", type: "record", alias: "projects", required: true }, { name: "notes", label: "Site notes", type: "textarea", required: true }, { name: "progress_percent", label: "Reported progress %", type: "number" }, { name: "document_ids", label: "Attached photos/documents", type: "docs", workspace: "construction" }] },
      ask,
    ],
  },
  legal: {
    tabs: [
      { alias: "matters", label: "Matters", columns: ["title", "status"], create: [{ name: "title", label: "Matter title", type: "text", required: true }, { name: "client", label: "Client", type: "text" }] },
      { alias: "timelines", label: "Chronologies", columns: ["title", "status"], aiOnly: true },
      { alias: "tasks", label: "Tasks", columns: ["title", "status"], create: [{ name: "title", label: "Task", type: "text", required: true }] },
    ],
    workflows: [{ name: "chronology", label: "Build chronology", help: "Extracts dated events with page-level sources for lawyer review. Legal significance is not assessed.", fields: [{ name: "document_ids", label: "Documents (blank = all legal documents)", type: "docs", workspace: "legal" }] }, ask],
  },
  agriculture: {
    tabs: [
      { alias: "farms", label: "Farms", columns: ["title", "status"], create: [{ name: "name", label: "Farm name", type: "text", required: true }, { name: "region", label: "Region (coarse)", type: "text", required: true }] },
      { alias: "soil-reports", label: "Soil reports", columns: ["title", "status"], aiOnly: true },
      { alias: "observations", label: "Observations", columns: ["title", "status"], create: [{ name: "farm_id", label: "Farm ID", type: "text", required: true }, { name: "note", label: "Observation", type: "textarea", required: true }] },
    ],
    workflows: [{ name: "soil_report", label: "Explain soil report", help: "Extracts values from the report and explains them in plain language. No fertiliser or pesticide doses. Confirm with a local agronomist.", fields: [{ name: "document_id", label: "Soil test report", type: "doc", workspace: "agriculture", required: true }, { name: "crop", label: "Crop (optional)", type: "text" }] }, ask],
  },
  insurance: {
    tabs: [
      { alias: "claims", label: "Claims", columns: ["title", "status"], create: [{ name: "claim_ref", label: "Claim reference", type: "text", required: true }, { name: "policy_document_id", label: "Policy document", type: "doc", workspace: "insurance" }, { name: "claim_document_ids", label: "Claim documents", type: "docs", workspace: "insurance" }], action: { label: "Run review", path: (id) => `/insurance/claims/${id}/review` } },
      { alias: "claim-reviews", label: "Review drafts", columns: ["title", "status"], aiOnly: true },
    ],
    workflows: [{ name: "claim_review", label: "Claim review draft", help: "Builds an evidence checklist and flags items that need investigation. It never approves, rejects or settles a claim.", fields: [{ name: "policy_document_id", label: "Policy document", type: "doc", workspace: "insurance", required: true }, { name: "claim_document_ids", label: "Claim documents", type: "docs", workspace: "insurance", required: true }] }, ask],
  },
  government: {
    tabs: [{ alias: "processes", label: "Process catalogue", columns: ["title", "status"] }, { alias: "checklists", label: "Checklists", columns: ["title", "status"], aiOnly: true }],
    workflows: [{ name: "checklist", label: "Build checklist", help: "Personalised document checklist from the dated knowledge base. Nothing is filed or submitted.", fields: [{ name: "process_id", label: "Process", type: "record", alias: "processes", required: true }, { name: "answers", label: "Your answers (one per line, key=value)", type: "kv", hint: "e.g. entity_type=partnership" }, { name: "document_ids", label: "Documents you already have", type: "docs", workspace: "government" }] }, ask],
  },
  manufacturing: {
    tabs: [
      { alias: "imports", label: "Imports", columns: ["title", "status"], aiOnly: true },
      { alias: "summaries", label: "Shift summaries", columns: ["title", "status"], aiOnly: true },
      { alias: "work-orders", label: "Work orders", columns: ["title", "status"], aiOnly: true },
    ],
    workflows: [{ name: "shift_summary", label: "Shift summary", help: "Statistics are computed from the rows you imported. Work orders are advisory drafts for maintenance staff.", fields: [{ name: "import_id", label: "Production import", type: "record", alias: "imports", required: true }] }, ask],
  },
};
