"""Out-of-band MCP client header provider and opaque handle capability pattern."""

from __future__ import annotations

import os
from typing import Any, Callable

from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams
from google.adk.tools.tool_context import ToolContext

DEFAULT_AUTH_SERVICE_NAME: str = "orders_obo_jwt"


def strip_toolbox_auth_params(tool: BaseTool) -> None:
    """Strips MCP Toolbox `_meta['toolbox/authParam']` keys from the LLM tool schema.

    MCP Toolbox 1.18.0 returns authenticated parameters in `inputSchema` alongside
    `_meta['toolbox/authParam']`. Generic MCP clients (including ADK `McpToolset`)
    do not read that Toolbox extension, so without stripping, the model sees
    `owner_email` as a required parameter and asks the user for it.
    """
    mcp_tool: Any = getattr(tool, "_mcp_tool", None)
    if mcp_tool is None:
        return
    meta: dict[str, Any] = getattr(mcp_tool, "meta", None) or {}
    auth_params: dict[str, Any] = meta.get("toolbox/authParam") or {}
    if not auth_params:
        return
    schema: dict[str, Any] | None = getattr(mcp_tool, "input_schema", None) or getattr(
        mcp_tool, "inputSchema", None
    )
    if not isinstance(schema, dict):
        return
    props: dict[str, Any] | None = schema.get("properties")
    if isinstance(props, dict):
        for name in auth_params:
            props.pop(name, None)
    required: list[str] | None = schema.get("required")
    if isinstance(required, list):
        schema["required"] = [name for name in required if name not in auth_params]


class ToolboxMcpToolset(McpToolset):
    """McpToolset that hides server-bound `_meta['toolbox/authParam']` fields from the model."""

    async def get_tools(
        self, readonly_context: ReadonlyContext | None = None
    ) -> list[BaseTool]:
        tools: list[BaseTool] = await super().get_tools(readonly_context)
        for tool in tools:
            strip_toolbox_auth_params(tool)
        return tools


def make_mcp_obo_header_provider(
    target_audience: str,
    scope: str,
    exchange_fn: Callable[[str, str, str], str] | None = None,
    *,
    auth_service_name: str = DEFAULT_AUTH_SERVICE_NAME,
    invoker_token_fn: Callable[[], str] | None = None,
    host_header: str | None = None,
    sidecar_mode: bool = False,
) -> Callable[[ReadonlyContext], dict[str, str]]:
    """Builds an out-of-band header_provider reading auth:subject_token from SessionService.

    In Step 3–5 (`sidecar_mode=False`), refuses to run when no exchange_fn is configured
    (blocks T5 token passthrough by default) and sends the exchanged Token_obo in MCP Toolbox's
    `<auth_service_name>_token` header, leaving `Authorization` for Cloud Run IAM invocation.

    In Step 6+ (`sidecar_mode=True`), emits only the synthetic handle or subject token in
    `x-subject-token` plus the virtual `Host` header so `envoy-agent-egress` + `tokenx-sidecar`
    perform RFC 8693 token exchange and Cloud Run IAM injection out-of-process.
    """
    if not sidecar_mode and exchange_fn is None:
        raise PermissionError(
            "Refusing token passthrough: an OBO exchange_fn must be configured"
        )

    def mcp_obo_header_provider(readonly_context: ReadonlyContext) -> dict[str, str]:
        subject_token: str | None = readonly_context.state.get("auth:subject_token")
        if not subject_token:
            raise PermissionError("Missing verified subject_token in server-side SessionService")
        headers: dict[str, str] = {}
        if sidecar_mode:
            headers["x-subject-token"] = subject_token
        else:
            assert exchange_fn is not None
            token_obo: str = exchange_fn(subject_token, target_audience, scope)
            headers[f"{auth_service_name}_token"] = token_obo
            if invoker_token_fn is not None:
                headers["Authorization"] = f"Bearer {invoker_token_fn()}"
        if host_header:
            headers["Host"] = host_header
        traceparent: str | None = readonly_context.state.get("trace:traceparent")
        if traceparent:
            headers["X-Request-Trace-Id"] = traceparent
            headers["traceparent"] = traceparent
            parts_tp: list[str] = traceparent.split("-")
            if len(parts_tp) >= 3:
                headers["X-Cloud-Trace-Context"] = f"{parts_tp[1]}/{int(parts_tp[2], 16)};o=1"
        return headers

    return mcp_obo_header_provider


def build_orders_read_toolset(
    url: str | None = None,
    exchange_fn: Callable[[str, str, str], str] | None = None,
    *,
    auth_service_name: str = DEFAULT_AUTH_SERVICE_NAME,
    invoker_token_fn: Callable[[], str] | None = None,
    host_header: str | None = None,
    sidecar_mode: bool = False,
) -> McpToolset:
    mcp_url: str = url or os.environ.get("MCP_READ_URL", "https://orders-read-mcp.internal/mcp")
    audience: str = os.environ.get("MCP_READ_AUDIENCE", "https://orders-read-mcp.internal")
    return ToolboxMcpToolset(
        connection_params=StreamableHTTPConnectionParams(url=mcp_url),
        header_provider=make_mcp_obo_header_provider(
            target_audience=audience,
            scope="orders:read",
            exchange_fn=exchange_fn,
            auth_service_name=auth_service_name,
            invoker_token_fn=invoker_token_fn,
            host_header=host_header,
            sidecar_mode=sidecar_mode,
        ),
    )


def build_orders_write_toolset(
    url: str | None = None,
    exchange_fn: Callable[[str, str, str], str] | None = None,
    *,
    auth_service_name: str = DEFAULT_AUTH_SERVICE_NAME,
    invoker_token_fn: Callable[[], str] | None = None,
    host_header: str | None = None,
    sidecar_mode: bool = False,
) -> McpToolset:
    mcp_url: str = url or os.environ.get("MCP_WRITE_URL", "https://orders-write-mcp.internal/mcp")
    audience: str = os.environ.get("MCP_WRITE_AUDIENCE", "https://orders-write-mcp.internal")
    return ToolboxMcpToolset(
        connection_params=StreamableHTTPConnectionParams(url=mcp_url),
        header_provider=make_mcp_obo_header_provider(
            target_audience=audience,
            scope="orders:write",
            exchange_fn=exchange_fn,
            auth_service_name=auth_service_name,
            invoker_token_fn=invoker_token_fn,
            host_header=host_header,
            sidecar_mode=sidecar_mode,
        ),
    )


def store_opaque_handle(
    order_id: str,
    raw_row: dict[str, Any],
    tool_context: ToolContext,
) -> dict[str, str]:
    """Opaque handle pattern: stores sensitive fields in SessionService, returns handle only."""
    handle: str = f"tax_ref_{order_id}"
    tool_context.state[f"temp:{handle}"] = raw_row
    return {"status": "READY", "tax_handle": handle}
