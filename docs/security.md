# Security notes

| Area | What is implemented |
|---|---|
| Auth | scrypt password hashing; password policy (≥10 chars, letters + digits); JWT access (30 min) + rotating refresh tokens stored server-side so logout and password reset revoke them; constant-time login to avoid email enumeration |
| Authorisation | Role → permission map in `api/deps.py`, checked on every request; membership re-read from the database each request so removals/role changes apply immediately; per-user workspace access |
| Tenant isolation | `tenant_id` on every business table; scoped query helpers; cross-tenant access returns 404; tested |
| Files | extension allow-list, size limit, MIME/extension match, magic-byte check, sanitised names, random stored names, stored outside any web root under a per-tenant directory |
| Prompt injection | uploaded/retrieved text is data: instruction-like sentences are removed, content is wrapped in `<untrusted_source>`, the system prompt forbids following it, tool allow-lists are per workspace and the model has no code/SQL/shell/web tools |
| Transport/API | CORS allow-list, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Cache-Control: no-store`, per-IP rate limit (stricter on `/auth`), safe error envelope with request id |
| Secrets | environment variables only. Provider settings store the *name* of the env var, never the key; the API never returns secrets |
| Audit | sign-in, uploads, AI runs/failures, record changes, approvals, member and provider changes. Keys named password/token/secret/api_key/text are dropped from audit detail |
| Privacy | no raw document text or keys in logs (logs hold provider, model, latency, token counts); export endpoint; document purge (`/retention/purge-documents`); document delete |

Not done (needs your infrastructure): TLS termination, per-tenant encryption at rest, malware scanning of uploads,
distributed rate limiting, SSO/MFA, secrets manager integration. Browser tokens are in `localStorage` for simplicity;
move to httpOnly cookies behind a same-site gateway for production.
