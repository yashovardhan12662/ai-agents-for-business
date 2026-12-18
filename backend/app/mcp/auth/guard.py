from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Iterator, Optional

from mcp.server.auth.provider import AccessToken, TokenVerifier

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError
from app.core.security import ROLE_PERMISSIONS, assert_mcp_tool_permission, decode_access_token


@dataclass(frozen=True)
class MCPCallerContext:
    caller_user_id: str = "agent-system"
    caller_role: str = "logistics_operator"
    caller_agent: str = "mcp_client"
    authenticated: bool = True
    transport: str = "in_memory"


_caller_ctx_var: ContextVar[Optional[MCPCallerContext]] = ContextVar("resqgrid_mcp_caller", default=None)


def get_current_caller() -> MCPCallerContext:
    ctx = _caller_ctx_var.get()
    if ctx is not None:
        return ctx
    return MCPCallerContext(
        caller_user_id="stdio-local-operator",
        caller_role="emergency_manager",
        caller_agent="local_mcp_client",
        authenticated=True,
        transport="stdio",
    )


@contextmanager
def bind_caller_context(caller: MCPCallerContext) -> Iterator[None]:
    token = _caller_ctx_var.set(caller)
    try:
        yield
    finally:
        _caller_ctx_var.reset(token)


def resolve_caller_from_headers(headers: Optional[dict]) -> MCPCallerContext:
    if not headers:
        return get_current_caller()
    lowered = {str(k).lower(): str(v) for k, v in headers.items()}
    auth_header = lowered.get("authorization", "")
    agent_name = lowered.get("x-resqgrid-agent", "http_mcp_client")
    settings = get_settings()

    if auth_header.lower().startswith("bearer "):
        raw_token = auth_header[7:].strip()
        if raw_token == settings.MCP_AUTH_TOKEN:
            role = lowered.get("x-resqgrid-role", "emergency_manager")
            if role not in ROLE_PERMISSIONS:
                role = "logistics_operator"
            return MCPCallerContext(
                caller_user_id=lowered.get("x-resqgrid-user", "mcp-service-account"),
                caller_role=role,
                caller_agent=agent_name,
                authenticated=True,
                transport="streamable_http",
            )
        claims = decode_access_token(raw_token)
        return MCPCallerContext(
            caller_user_id=str(claims.get("user_id", claims.get("sub", "unknown"))),
            caller_role=str(claims.get("role", "viewer")),
            caller_agent=agent_name,
            authenticated=True,
            transport="streamable_http",
        )

    if lowered.get("x-mcp-token") == settings.MCP_AUTH_TOKEN:
        return MCPCallerContext(
            caller_user_id=lowered.get("x-resqgrid-user", "mcp-service-account"),
            caller_role=lowered.get("x-resqgrid-role", "emergency_manager"),
            caller_agent=agent_name,
            authenticated=True,
            transport="streamable_http",
        )

    raise AuthenticationError("Missing or invalid MCP authorization credentials.")


def authorize_tool_call(tool_name: str, headers: Optional[dict] = None) -> MCPCallerContext:
    caller = resolve_caller_from_headers(headers) if headers and ("authorization" in {k.lower() for k in headers} or "x-mcp-token" in {k.lower() for k in headers}) else get_current_caller()
    assert_mcp_tool_permission(caller.caller_role, tool_name)
    return caller


class ResqGridTokenVerifier(TokenVerifier):
    """Official MCP 2.x TokenVerifier validating RESQGRID JWTs or service MCP tokens."""

    async def verify_token(self, token: str) -> AccessToken | None:
        settings = get_settings()
        if token == settings.MCP_AUTH_TOKEN:
            return AccessToken(
                token=token,
                client_id="resqgrid-service-agent",
                scopes=["mcp:invoke", "emergency_manager"],
            )
        try:
            claims = decode_access_token(token)
            role = str(claims.get("role", "viewer"))
            perms = sorted(list(ROLE_PERMISSIONS.get(role, set())))
            return AccessToken(
                token=token,
                client_id=str(claims.get("user_id", claims.get("sub", "user"))),
                scopes=perms,
            )
        except Exception:
            return None
