from fastapi import APIRouter

from app.api.v1 import (
    ai,
    approvals,
    auth,
    documents,
    domain_actions,
    integrations,
    platform,
    records,
    tenants,
    wholesale,
)

api = APIRouter(prefix="/api/v1")
# Order matters: specific routers first, the generic /{workspace}/{kind} CRUD router last.
for r in (auth.router, tenants.router, platform.router, platform.health, documents.router, ai.router, approvals.router, integrations.router, wholesale.router, domain_actions.router, records.router):
    api.include_router(r)
