# Architecture

NexaOps AI is a modular monolith: one FastAPI service, one Next.js frontend, one database. The seven workspaces are
domain modules on shared platform services. It is **not** one model acting as seven professionals.

```
Browser (Next.js, no secrets)
   │  HTTPS + Bearer JWT
FastAPI  ── middleware: request id · secure headers · rate limit · CORS
   ├─ api/v1/*            thin routers (parse → service → envelope)
   ├─ api/deps.py         auth → tenant context → role permission → workspace access
   ├─ services/           documents, extraction, approvals, audit, auth, storage, scope
   ├─ ai/
   │   ├─ providers/      LLMProvider protocol: mock · OpenAI-compatible (Groq, OpenAI) · Gemini
   │   ├─ retrieval/      Retriever protocol + local keyword retriever (adapter boundary for Qdrant)
   │   ├─ safety/         prompt-injection sanitiser, output policy filter
   │   ├─ prompts/        versioned prompt templates (separate from logic)
   │   └─ workflows/      AIWorkflow base + runner; generic "ask" workflow
   └─ domains/<ws>/       deterministic rules + workflow + approval handlers per workspace
Database: SQLite (default, zero setup) or PostgreSQL. Files: local disk behind a FileStore interface.
```

## Workflow pipeline (`ai/workflows/base.py`)
1. `validate_input` — reject bad input before any work.
2. `gather_context` — tenant-scoped, **deterministic** facts (stock, prices, totals, dates, schedule variance, statistics).
3. `retrieve` — passages from the tenant's own documents, each with document id, filename, page, section, snippet.
4. `short_circuit` — if there is nothing to analyse (e.g. no evidence) the model is not called and the answer says so.
5. `call_model` — untrusted passages are sanitised and wrapped in `<untrusted_source>` tags; JSON output is validated
   with Pydantic; one retry on malformed output, then a safe failure (nothing is saved).
6. citations are filtered to ids that were actually retrieved (invented ids are dropped).
7. output safety filter (decision language, dosages, certification claims).
8. `finalize` — domain code writes **drafts** and an `Approval`. Run, tokens, latency and provider are persisted.

## Human approval
AI never changes business state directly. `services/approvals.py` holds a registry of handlers
(`wholesale.confirm_order`, `wholesale.issue_invoice`, `record.promote`). A handler runs only when a user with the
`approve` permission approves. Handlers change records inside NexaOps only; no external integration is called.

## Multi-tenancy
Every tenant table has `tenant_id`. Queries go through `services/scope.py` (`scoped`, `get_scoped`); a record that
belongs to another tenant returns the same 404 as a missing one. Files are stored under `STORAGE_DIR/<tenant_id>/`.
Retrieval filters by tenant in SQL. Tests in `tests/test_auth_and_isolation.py` cover documents, records, products,
approvals, AI runs, search and membership routes.

## Choices that differ from the original brief (see README "Known limitations")
Synchronous SQLAlchemy (FastAPI runs sync routes in a thread pool), `create_all` instead of Alembic, FastAPI
background tasks instead of Celery/Dramatiq + Redis, keyword retrieval instead of a vector database, LangGraph not used
(the workflows are short linear pipelines that don't need a state graph).
