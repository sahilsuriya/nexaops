# AI safety rules enforced in code

- **Drafts only.** Orders, invoices, reports, chronologies, claim reviews, checklists, work orders are created as
  `draft` and need an approver. Approved records are locked against edit/delete.
- **No external actions.** No payments, notices, filings, purchase orders, claim decisions, machine control or messages.
- **Deterministic numbers.** Stock = ledger sum; prices come from saved customer prices/list prices; totals use `Decimal`;
  schedule/budget variance, date checks, duplicate-invoice flags and production statistics are plain code.
- **Evidence or silence.** `ask` returns "I don't have enough evidence…" without calling the model when retrieval is empty.
- **Citations are real.** Only source ids that were retrieved survive; each carries filename, page, section, snippet.
- **Workspace limits.** Legal: no statutes/case law unless in an uploaded source, lawyer-review flag. Agriculture: no
  doses (regex filter removes them), expert-confirmation flag. Insurance: neutral "needs investigation" flags, decision
  field reads "NOT DECIDED", decision language is filtered. Government: nothing is filed; dated source shown; stale
  entries flagged. Construction/manufacturing: advisory only, no safety certification claims, no machine connection.
- **Mock mode is honest.** Output is prefixed "[Demo output — built-in mock provider…]", runs are flagged `is_mock`, and
  the UI shows a "demo" badge. The mock only restates already-computed facts.
- **Uncertainty.** Qualitative `evidence_status` (supported / partial / insufficient); no fake confidence scores.
- **Idempotency.** `Idempotency-Key` on AI runs prevents duplicate drafts on retry.

## Evaluation
Unit/integration tests cover malformed output (retry then fail), provider timeout/unavailable, empty retrieval,
prompt injection, invented citations, decision/dosage filtering, ambiguity handling and approval gating.
A recommended next step is a per-workflow evaluation set (informal orders, date extraction, clause retrieval, missing
documents) scored separately for retrieval, extraction accuracy, tool use and safety. Consider fine-tuning only if such
evaluations show a repeatable gap that prompting and retrieval cannot close.
