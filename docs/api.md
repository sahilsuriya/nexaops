# API

Base path `/api/v1`. Interactive docs at `http://localhost:8000/docs` (development only).
Success: `{ "data": ..., "meta": {...} }`. Lists add `meta.total/page/page_size` (`?page=&page_size=&sort=`).
Errors: `{ "error": { "code", "message", "details", "request_id" } }`.

Auth: `POST /auth/register|login|refresh|logout|forgot-password|reset-password|accept-invite|switch-tenant`, `GET /auth/me`.
Tenants: `GET/POST /tenants`, `GET /tenants/{id}/members`, `POST /tenants/{id}/members/invite`, `PATCH|DELETE /tenants/{id}/members/{member_id}`.
Platform: `GET /workspaces`, `GET|PUT /workspaces/{key}/settings`, `GET /audit-logs`, `GET /analytics/overview`, `GET /export`,
`GET|PUT|DELETE /settings/provider`, `POST /settings/provider/test`, `POST /retention/purge-documents`, `GET /health/live|ready`.
Documents: `POST /documents/upload` (multipart: `workspace`, `file`), `GET /documents`, `GET /documents/search?q=`,
`GET|DELETE /documents/{id}`, `GET /documents/{id}/status`, `POST /documents/{id}/retry`.
AI: `GET /ai/workspaces/{key}/workflows`, `POST /ai/workspaces/{key}/run` (`{workflow, input, conversation_id?}`, header `Idempotency-Key`),
`GET /ai/runs`, `GET /ai/runs/{id}`, `POST /ai/runs/{id}/feedback`, `GET|POST /conversations`, `GET|POST /conversations/{id}/messages`.
Approvals: `GET /approvals`, `GET /approvals/{id}`, `POST /approvals/{id}/approve|reject|request-changes`, `PATCH /approvals/{id}` (edit proposal).
Wholesale: `/wholesale/products|customers|inventory|orders|invoices|dashboard`, `PUT /wholesale/customers/{c}/prices/{p}`,
`POST /wholesale/inventory/movements`, `POST /wholesale/orders/{id}/invoice-request`.
Domain records (generic list/create/get/update/delete): `/construction/{projects|reports|issues|materials}`,
`/legal/{matters|timelines|tasks}`, `/agriculture/{farms|soil-reports|observations|crop-cycles}`,
`/insurance/{claims|claim-reviews|policies}`, `/government/{processes|checklists}`, `/manufacturing/{imports|summaries|work-orders|machines}`,
`/wholesale/suppliers`. Extras: `POST /insurance/claims/{id}/review`, `GET /legal/compare?doc_a=&doc_b=`,
`POST /manufacturing/production/import`, `GET /manufacturing/analytics?import_id=`.

Roles → permissions: `tenant_admin` all; `manager` read, audit, reports, export; `operator` read, write, upload, run_ai, reports;
`reviewer` read, approve, reports.
