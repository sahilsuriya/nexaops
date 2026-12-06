import asyncio
import json
import os
from urllib.parse import urlsplit

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from mcp.shared.exceptions import McpError

from app.core.config import get_settings
from app.core.errors import ValidationFailed


def validate_mcp_endpoint(endpoint: str) -> str:
    parsed = urlsplit(endpoint.strip())
    settings = get_settings()
    hostname = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme != "https" or not hostname or parsed.username or parsed.password or parsed.fragment:
        raise ValidationFailed("MCP endpoints must be HTTPS URLs without embedded credentials or fragments")
    if hostname not in settings.mcp_allowed_host_list:
        raise ValidationFailed("MCP server host is not allow-listed by the platform operator")
    return endpoint.strip()


def _headers(secret_ref: str | None) -> dict[str, str]:
    if not secret_ref:
        return {}
    secret = os.environ.get(secret_ref)
    if not secret:
        raise ValidationFailed(f"The configured MCP secret reference {secret_ref} is not set on the server")
    return {"Authorization": f"Bearer {secret}"}


def _http_client_factory(
    headers: dict[str, str] | None = None,
    timeout: httpx.Timeout | None = None,
    auth: httpx.Auth | None = None,
) -> httpx.AsyncClient:
    return httpx.AsyncClient(headers=headers, timeout=timeout, auth=auth, follow_redirects=False)


async def _discover(endpoint: str, headers: dict[str, str]) -> list[dict]:
    async with streamablehttp_client(
        endpoint,
        headers=headers,
        timeout=15,
        sse_read_timeout=20,
        httpx_client_factory=_http_client_factory,
    ) as (read_stream, write_stream, _):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            result = await session.list_tools()
    if len(result.tools) > 100:
        raise ValidationFailed("MCP server returned too many tools; limit it to 100")
    tools = []
    for tool in result.tools:
        schema = tool.inputSchema
        if not tool.name or len(tool.name) > 120 or len(json.dumps(schema)) > 32_000:
            raise ValidationFailed("MCP server returned an invalid tool name or oversized input schema")
        tools.append(
            {
                "name": tool.name,
                "description": (tool.description or "")[:500],
                "input_schema": schema,
            }
        )
    return tools


def discover_mcp_tools(endpoint: str, secret_ref: str | None = None) -> list[dict]:
    safe_endpoint = validate_mcp_endpoint(endpoint)
    headers = _headers(secret_ref)
    try:
        return asyncio.run(_discover(safe_endpoint, headers))
    except (httpx.HTTPError, McpError, TimeoutError) as exc:
        raise ValidationFailed("Could not initialize the MCP server or list its tools") from exc
