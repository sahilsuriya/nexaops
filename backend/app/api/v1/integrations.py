import re

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.api.deps import Ctx, require
from app.core.errors import ValidationFailed
from app.db.session import get_db
from app.models.wholesale import MCPConnector
from app.schemas.common import ok
from app.services import audit
from app.services.mcp_client import discover_mcp_tools, validate_mcp_endpoint
from app.services.scope import get_scoped, scoped

router = APIRouter(prefix="/integrations/mcp", tags=["integrations"])
_SECRET_REF = re.compile(r"^[A-Z][A-Z0-9_]{2,99}$")


class ConnectorIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    endpoint: str = Field(min_length=10, max_length=500)
    secret_ref: str | None = Field(default=None, max_length=100)

    @field_validator("secret_ref")
    @classmethod
    def valid_secret_ref(cls, value: str | None) -> str | None:
        if value and not _SECRET_REF.fullmatch(value):
            raise ValueError("Use the name of a server environment variable, not a secret value")
        return value


class ConnectorToolsIn(BaseModel):
    allowed_tools: list[str] = Field(default_factory=list, max_length=100)
    enabled: bool = False


def _out(connector: MCPConnector) -> dict:
    return {
        "id": connector.id,
        "name": connector.name,
        "endpoint": connector.endpoint,
        "secret_ref": connector.secret_ref,
        "available_tools": connector.available_tools,
        "allowed_tools": connector.allowed_tools,
        "enabled": connector.enabled,
    }


@router.get("")
def list_connectors(ctx: Ctx = Depends(require("manage_settings")), db: Session = Depends(get_db)):
    rows = db.scalars(scoped(MCPConnector, ctx.tenant_id).order_by(MCPConnector.name))
    return ok([_out(row) for row in rows])


@router.post("", status_code=201)
def create_connector(body: ConnectorIn, ctx: Ctx = Depends(require("manage_settings")), db: Session = Depends(get_db)):
    endpoint = validate_mcp_endpoint(body.endpoint)
    connector = MCPConnector(
        tenant_id=ctx.tenant_id,
        name=body.name.strip(),
        endpoint=endpoint,
        secret_ref=body.secret_ref,
        available_tools=[],
        allowed_tools=[],
        enabled=False,
    )
    db.add(connector)
    db.flush()
    audit.record(
        db,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user.id,
        action="mcp.connector_created",
        entity_type="mcp_connector",
        entity_id=connector.id,
    )
    db.commit()
    return ok(_out(connector))


@router.post("/{connector_id}/discover")
def discover_tools(connector_id: str, ctx: Ctx = Depends(require("manage_settings")), db: Session = Depends(get_db)):
    connector = get_scoped(db, MCPConnector, connector_id, ctx.tenant_id)
    tools = discover_mcp_tools(connector.endpoint, connector.secret_ref)
    connector.available_tools = tools
    available_names = {tool["name"] for tool in tools}
    connector.allowed_tools = [name for name in connector.allowed_tools if name in available_names]
    audit.record(
        db,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user.id,
        action="mcp.tools_discovered",
        entity_type="mcp_connector",
        entity_id=connector.id,
        detail={"tool_count": len(tools)},
    )
    db.commit()
    return ok(_out(connector))


@router.put("/{connector_id}")
def configure_tools(
    connector_id: str,
    body: ConnectorToolsIn,
    ctx: Ctx = Depends(require("manage_settings")),
    db: Session = Depends(get_db),
):
    connector = get_scoped(db, MCPConnector, connector_id, ctx.tenant_id)
    available = {tool["name"] for tool in connector.available_tools}
    selected = list(dict.fromkeys(body.allowed_tools))
    if any(name not in available for name in selected):
        raise ValidationFailed("Allowed tools must be selected from the most recently discovered tool list")
    if body.enabled and not selected:
        raise ValidationFailed("Select at least one allowed tool before enabling this connector")
    connector.allowed_tools = selected
    connector.enabled = body.enabled
    audit.record(
        db,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user.id,
        action="mcp.connector_configured",
        entity_type="mcp_connector",
        entity_id=connector.id,
        detail={"enabled": connector.enabled, "allowed_tool_count": len(selected)},
    )
    db.commit()
    return ok(_out(connector))


@router.delete("/{connector_id}", status_code=204)
def delete_connector(connector_id: str, ctx: Ctx = Depends(require("manage_settings")), db: Session = Depends(get_db)):
    connector = get_scoped(db, MCPConnector, connector_id, ctx.tenant_id)
    db.delete(connector)
    audit.record(
        db,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user.id,
        action="mcp.connector_deleted",
        entity_type="mcp_connector",
        entity_id=connector.id,
    )
    db.commit()
