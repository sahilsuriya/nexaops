# NexaOps AI

One product, seven separate AI workspaces — **Wholesale, Construction, Legal, Agriculture, Insurance, Government, Manufacturing** —
sharing sign-in, tenants, documents, approvals, audit and a provider-agnostic LLM gateway (**Groq supported**).

AI output is always a **draft**. Nothing is confirmed, invoiced, filed, paid, sent or decided until a person with the
right role approves it in the approval queue, and approval only updates records inside NexaOps.
Every AI result carries the notice **"AI-generated — verify before acting."**

```
backend/   FastAPI · SQLAlchemy 2 · Pydantic v2 · tests      frontend/  Next.js 14 (App Router) · TypeScript · Tailwind
infra/     docker-compose.yml (PostgreSQL + API + web)       docs/      architecture · api · security · ai-safety
```

---

## 1. Quick start (no Docker, no API key — about 3 minutes)

**Requirements:** Python 3.12+, Node.js 20+ (npm).

```bash
# 0) from the project root
cp .env.example .env            # defaults work as-is: mock AI, SQLite, demo data

# 1) Backend  (terminal 1)
cd backend
python3 -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
#   API:   http://localhost:8000     Docs: http://localhost:8000/docs
#   First start creates the database and seeds the synthetic demo organisation.

# 2) Frontend (terminal 2)
cd frontend
npm install
npm run dev
#   App:   http://localhost:3000
```

Open http://localhost:3000, click **"Development: fill demo credentials"**, and sign in.

| Demo user (development only) | Role | Password |
|---|---|---|
| `demo@nexaops.local` | tenant admin | `DemoPass123!` |
| `operator@nexaops.local` | operator (runs AI, uploads) | `DemoPass123!` |
| `reviewer@nexaops.local` | reviewer (approves drafts) | `DemoPass123!` |
| `manager@nexaops.local` | manager (reports, audit) | `DemoPass123!` |

These users and all demo data are **synthetic**, are created only when `APP_ENV=development`, and are never seeded otherwise.
Re-seed from scratch: stop the API, delete `backend/nexaops.db` and `backend/storage/`, start again.

For wholesale, configure the seller GST profile in **Settings**, then add HSN codes, customer state/GST details and preferred suppliers. Confirming an order creates an invoice draft; issuing it still requires approval. Low stock at or below a product's reorder threshold creates an in-app purchase-order draft for review; this version does not send it to suppliers. GST output is a configurable draft and must be checked by your tax professional.

Organisation administrators can configure remote MCP endpoints in **Integrations**. The server operator must explicitly set `MCP_ALLOWED_HOSTS` to approved HTTPS hostnames. Connector secrets remain server-side and are referenced by environment-variable name. Tool discovery and allowlisting are available; automatic AI tool execution and cross-system reporting are not part of this first release.

## 2. Using Groq

1. Create a key at https://console.groq.com/keys.
2. In `.env` set:
   ```
   LLM_PROVIDER=groq
   GROQ_API_KEY=your_key_here
   GROQ_MODEL=llama-3.3-70b-versatile     # any model ID available on your Groq account
   ```
3. Restart the API. In the app open **Settings → AI model provider → Test connection**.

Groq is called through its OpenAI-compatible endpoint (`GROQ_BASE_URL`), requesting JSON output. Model IDs are never
hard-coded — change `GROQ_MODEL` if Groq retires or renames a model. Outputs are validated against strict schemas
(one retry, then a safe failure). OpenAI (`LLM_PROVIDER=openai`) and Gemini (`gemini`) are supported the same way.
Admins can also override the provider per organisation in Settings; the key itself always stays in the server
environment (Settings stores only the *name* of the environment variable).

> The Groq adapter was verified against a local OpenAI-compatible stub (auth header, JSON mode, token accounting) but
> **not against the live Groq service** in this build environment. Use *Test connection* first.

## 3. Docker Compose (PostgreSQL)

```bash
cp .env.example .env
docker compose -f infra/docker-compose.yml up --build
# web http://localhost:3000   api http://localhost:8000
```
> Compose and the PostgreSQL path were written but **not run** in the build environment (no Docker available there);
> expect to fix small issues. The test suite and the manual path above run on SQLite.

## 4. Try the main scenarios (mock mode works for all)

| Workspace | What to try |
|---|---|
| **Wholesale** | AI assistant → *Draft an order*: `Prepare a draft order for 50 bags of premium basmati rice for Rahul at his saved price.` You get a draft with price + stock evidence (Rahul's saved ₹2,380 vs list ₹2,450), totals computed by code, and an approval. Stock changes only after **Approvals → Approve**. Try `50 bags of basmati rice for Rahul` to see it ask which product you mean. Dashboard shows revenue, estimated margin, stock, reorder suggestions, overdue invoices. |
| **Construction** | *Daily site report*: pick the demo project, paste notes, optionally attach `demo_site_notes.txt`. Overdue milestone and budget variance are computed from project data; observed vs inferred are separated. |
| **Legal** | *Build chronology* over `demo_case_file.txt` → dated events with page-level sources. Review/approve as a draft. |
| **Agriculture** | *Explain soil report* on `demo_soil_test.txt` → extracted values, report-stated ratings/ranges only, questions for an agronomist, no doses. |
| **Insurance** | *Claim review draft*: policy `demo_policy.txt` + the demo claim documents → checklist (identity proof missing), duplicate-invoice flag ("needs investigation"), quoted clauses. Decision reads **NOT DECIDED**. |
| **Government** | *Build checklist* for the demo process; answer `entity_type=partnership`; attach `demo_identity_proof.txt` → provided/missing list with a dated source. |
| **Manufacturing** | *Imports → Import CSV/XLSX* with `backend/sample_data/production_sample.csv` → *Shift summary*: attainment, downtime reasons, z-score anomalies, data-quality issues, draft work order. |

Also: **Documents** (upload, status, retry, search with page references), **Approvals** (approve / reject / request changes / edit),
**Analytics** (charts, run history, JSON export), **Team** (roles, invites — the invite code is shown on screen in development),
**Audit log**, **Settings**, **Integrations** (what is and isn't connected).

## 5. Tests and checks

```bash
cd backend
source .venv/bin/activate
pytest -q            # 34 tests: auth, RBAC, tenant isolation, uploads, approvals, all 7 workflows, safety, failures
ruff check app tests

cd ../frontend
npm test             # component tests (vitest)
npm run lint         # TypeScript type-check
npm run build        # production build
```
Backend tests cover: tenant isolation across documents/records/products/approvals/runs/search; role permissions;
the basmati scenario end to end (draft → approval → stock change); no state change before approval; malformed model
output (retry then fail), provider timeout/unavailable, empty retrieval, prompt injection, invented citations;
idempotency keys; upload validation; failed extraction + retry.

## 6. Configuration (`.env`)

See `.env.example`. Key variables: `APP_ENV` (`development` enables demo seed and on-screen dev tokens), `SECRET_KEY`
(≥32 chars; **required** when not development), `DATABASE_URL`, `CORS_ORIGINS`, `STORAGE_DIR`, `MAX_UPLOAD_MB`,
`LLM_PROVIDER`, `GROQ_*`, `OPENAI_*`, `GEMINI_*`, `NEXT_PUBLIC_API_URL` (frontend → API address; baked at build time).

Optional OCR for image uploads: `pip install -e ".[ocr]"` and install the Tesseract binary. Without it, image uploads
are marked **failed** with a clear reason (never silently "successful").

## 7. Architecture and safety (short)

Details in `docs/`. Highlights: deterministic code computes stock, prices, totals, dates, variances and statistics; the
model only extracts and drafts; retrieved text is treated as untrusted data; citations are limited to passages that were
actually retrieved; each workspace has its own workflows, limits and allow-listed tools; roles are enforced server-side;
everything is tenant-scoped; important events are audited.

## 8. Known limitations (please read)

This is an MVP foundation, not a finished product. Deviations from the original brief:

- **No Alembic migrations** — tables are created with `create_all` on startup. Add Alembic before changing schemas on real data.
- **No Redis / Celery / Dramatiq** — document extraction uses FastAPI background tasks; rate limiting is in-process (per instance).
- **Synchronous DB layer** (SQLAlchemy sync in FastAPI's thread pool), not async.
- **Retrieval is keyword-based** (TF-IDF style) — no embeddings, no Qdrant adapter yet; the `Retriever` interface is the seam. No S3 adapter (the `FileStore` interface is ready).
- **LangGraph is not used**; the workflows are short linear pipelines.
- **Voice orders**: text input only (a transcription adapter is not implemented). **Photos** are listed but not analysed (no vision model wired in). **Weather, legal-research and government sources** are not connected; demo content is synthetic.
- **Mock provider** is rule-based: it restates deterministic facts and parses simple English/Hinglish orders. Real quality depends on the model you configure and has not been evaluated; build an evaluation set before relying on any workflow.
- **Frontend**: tokens are kept in `localStorage`; no full end-to-end browser test (Playwright) or automated accessibility audit; i18n (Marathi/Hindi/English) is not implemented in the UI yet — strings are plain English and business logic contains no translations. Export is JSON/print only (no PDF/DOCX).
- Forgot-password and invitations are mocked (codes shown on screen in development).
- Not independently security-reviewed. See `docs/security.md` for what is and isn't covered.
- Verified here: backend tests, lint, frontend type-check/build/component tests, live API smoke runs on SQLite. Not verified: Docker Compose/PostgreSQL, live Groq, real browsers.

AI output is not professional, legal, medical, engineering or financial advice, and is not a verified fact or an official decision.

## 9. Complete feature test guide

Use this checklist to exercise the application locally. Run it with development/demo data only; the database persists
between runs, so use the reset instructions in section 1 if you want to start over. Do not enter real customer, legal,
health, financial, or other sensitive production data.

### Start the application and run automated checks (Windows PowerShell)

Open two PowerShell terminals from the project root:

```powershell
# Terminal 1: API
cd .\backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --port 8000
```

```powershell
# Terminal 2: web app
cd .\frontend
npm run dev
```

If frontend dependencies have not been installed yet, run `npm install` once from `frontend` first. Open
http://localhost:3000 and sign in with one of the development users listed in section 1. API documentation is at
http://localhost:8000/docs.

Run the automated checks from the project root:

```powershell
cd .\backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check app tests
cd ..\frontend
npm test
npm run lint
npm run build
```

### Manual end-to-end checklist

1. **Sign-in, roles, and workspaces**
   - Sign in as the demo admin, operator, reviewer, and manager. Confirm each can access the expected pages and actions
     for their role; for example, an operator can create drafts while a reviewer can approve them.
   - Open each enabled workspace and try its scenario in section 4: Wholesale, Construction, Legal, Agriculture,
     Insurance, Government, and Manufacturing.
   - Confirm AI-produced content is marked as a draft and includes the AI verification notice. A draft must not change
     business records until it is approved.
2. **Documents and knowledge**
   - Upload one of the sample files described in section 4, choose its workspace, and wait for processing to finish.
   - Check the document status, search for a phrase in it, and verify any displayed source/page references point to
     uploaded content. If extraction fails, confirm the UI shows the failure and offers a retry rather than reporting
     success.
3. **Approvals, analytics, audit, and settings**
   - Create a draft as an operator, then use a reviewer to approve it. Also try reject (with a reason) and request
     changes; confirm the relevant status and audit entry are updated.
   - Open Analytics and check a report, run history, and JSON export. Review the Audit log after an approval.
   - In Team, try the development invite flow and role display. In Settings, review workspace/provider configuration;
     use **Test connection** only when a provider is configured.
4. **Business action center**
   - Open **Action center** from the sidebar or bell icon. Confirm it summarizes pending approvals and failed document
     processing, plus low stock and overdue invoices when Wholesale is enabled.
   - Follow each **Open related workflow** link and use **Refresh** to recheck. Leave the page open for a minute to
     verify automatic refresh. If an API request fails, the page should show an error instead of reporting an all-clear.
   - These are in-app live checks while the page is open, not scheduled alerts, email, or push notifications.
5. **Wholesale order and inventory**
   - In the Wholesale AI assistant, try the premium basmati/Rahul example in section 4. Check the draft's customer
     price and stock evidence, and confirm inventory is unchanged before approval.
   - Approve the order as a reviewer and confirm it becomes confirmed and stock decreases. Try an ambiguous request
     such as `50 bags of basmati rice for Rahul`; it should ask for clarification rather than creating an order.
   - Open the Wholesale dashboard and check stock, reorder suggestions, sales/margin estimates, and overdue invoices.
6. **Wholesale GST invoice**
   - As an organisation admin, save the seller legal name, a valid development GSTIN, registered address, and two-digit
     GST state code in the Wholesale GST invoice profile. Configure the product's GST rate and 4–8 digit HSN code,
     and the customer's address, legal name, state code, and GSTIN when applicable.
   - Approve an order for that customer. Open **Wholesale → Invoices**: an invoice draft should appear, but must not
     yet be issued. Open it and verify the saved seller/customer details, HSN, line amounts, totals, and tax split.
   - Select **Request issue approval**, then approve the invoice request as a reviewer. Confirm the invoice status
     changes to issued and that its detail page can be printed. Use matching seller/customer state codes to check
     CGST + SGST; use different state codes to check IGST.
   - For a validation check, omit a required tax detail and request issue: the invoice should remain a draft and show
     missing information rather than being issued. GST output is a draft and must be verified by a qualified tax
     professional before real use.
7. **Low-stock purchase-order draft**
   - Add a development supplier. Create a test product with an opening quantity, reorder threshold, and that preferred
     supplier; for example, use 100 units on hand and a threshold of 10.
   - Reduce inventory to the threshold by approving an order, or use the authenticated
     `POST /api/v1/wholesale/inventory/movements` endpoint in `/docs` with an adjustment for the test product.
   - Open **Wholesale → Purchase orders** and confirm one draft exists for the preferred supplier. Check the approval
     queue and review the purchase order. Repeating a low-stock event while that draft is open should not create a
     duplicate.
   - This release creates an in-app purchase-order draft only. Approval does not email or otherwise notify the
     supplier, and no supplier notification is sent automatically.
8. **MCP connector configuration (optional; needs your own test server)**
   - Use a reachable HTTPS Streamable HTTP MCP server that you control. In the backend environment, set
     `MCP_ALLOWED_HOSTS` to its exact hostname (hostnames are comma-separated; do not include `https://`) and restart
     the API. If it needs a bearer token, store the token in the backend environment and enter only its environment
     variable name as the connector's secret reference in the UI.
   - As an organisation admin, open **Integrations**, add the connector, select **Test connection & discover tools**,
     select only the tools to allow, enable the connector, and save. Confirm a hostname not in `MCP_ALLOWED_HOSTS`
     is rejected. If possible, sign into a second organisation and confirm it cannot see or edit the first
     organisation's connector.
   - Do not paste a token into the UI or commit it to source control. Discovery and allowlisting are testable here;
     AI workflows do not invoke the discovered tools in this release.

### Features not included in this release

The app does not yet send supplier notifications, run scheduled alert checks, provide natural-language reports across
external systems, or execute MCP tools from AI workflows. Low-stock purchase orders are created when inventory changes,
not by a background scheduler. The Integrations page identifies several other providers as not connected; their cards
are informational, not working integrations.
