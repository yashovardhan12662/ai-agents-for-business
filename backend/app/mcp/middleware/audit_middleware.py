import logging
import time
from typing import Any, Awaitable, Callable

from mcp import MCPError
from mcp.server.lowlevel.server import HandlerResult, ServerMiddleware, ServerRequestContext

from app.core.exceptions import ResqGridError
from app.core.rate_limit import SlidingWindowRateLimiter
from app.database.session import session_scope
from app.mcp.auth.guard import authorize_tool_call, get_current_caller
from app.services.audit_service import record_mcp_tool_log

logger = logging.getLogger("resqgrid.mcp.middleware")


class ResqGridAuditMiddleware(ServerMiddleware[Any]):
    """MCP 2.x ServerMiddleware enforcing RBAC tool permissions, rate limits, and persistent audit logs."""

    def __init__(self, max_calls_per_minute: int = 300) -> None:
        self._rate_limiter = SlidingWindowRateLimiter(max_requests=max_calls_per_minute, window_seconds=60)

    async def __call__(
        self,
        ctx: ServerRequestContext[Any, Any],
        call_next: Callable[[ServerRequestContext[Any, Any]], Awaitable[HandlerResult]],
    ) -> HandlerResult:
        method = ctx.method
        if method != "tools/call":
            return await call_next(ctx)

        params = ctx.params if isinstance(ctx.params, dict) else {}
        tool_name = str(params.get("name", "unknown"))
        arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}

        # Extract HTTP headers if running under Streamable HTTP
        headers = None
        request_obj = getattr(ctx, "request", None)
        if request_obj is not None and hasattr(request_obj, "headers"):
            headers = dict(request_obj.headers)

        started = time.perf_counter()
        caller = get_current_caller()
        try:
            caller = authorize_tool_call(tool_name, headers)
            allowed, retry_after = self._rate_limiter.check(f"{caller.caller_user_id}:{tool_name}")
            if not allowed:
                raise MCPError(code=-32005, message=f"MCP tool rate limit exceeded. Retry in {retry_after}s.")

            result = await call_next(ctx)
            duration_ms = int((time.perf_counter() - started) * 1000)

            try:
                async with session_scope() as db:
                    await record_mcp_tool_log(
                        db,
                        tool_name=tool_name,
                        caller_agent=caller.caller_agent,
                        caller_user_id=caller.caller_user_id,
                        caller_role=caller.caller_role,
                        request_params=arguments,
                        response_summary={"ok": True},
                        status="success",
                        duration_ms=duration_ms,
                    )
            except Exception as log_exc:
                logger.warning("Failed persisting MCP audit log for %s: %s", tool_name, log_exc)

            return result
        except ResqGridError as dom_exc:
            duration_ms = int((time.perf_counter() - started) * 1000)
            try:
                async with session_scope() as db:
                    await record_mcp_tool_log(
                        db,
                        tool_name=tool_name,
                        caller_agent=caller.caller_agent,
                        caller_user_id=caller.caller_user_id,
                        caller_role=caller.caller_role,
                        request_params=arguments,
                        response_summary={"error": dom_exc.code},
                        status="denied" if dom_exc.status_code in (401, 403) else "error",
                        error_message=dom_exc.message,
                        duration_ms=duration_ms,
                    )
            except Exception:
                pass
            raise MCPError(code=-32003, message=dom_exc.message) from dom_exc
        except Exception as exc:
            duration_ms = int((time.perf_counter() - started) * 1000)
            try:
                async with session_scope() as db:
                    await record_mcp_tool_log(
                        db,
                        tool_name=tool_name,
                        caller_agent=caller.caller_agent,
                        caller_user_id=caller.caller_user_id,
                        caller_role=caller.caller_role,
                        request_params=arguments,
                        response_summary={"error": "internal"},
                        status="error",
                        error_message=str(exc),
                        duration_ms=duration_ms,
                    )
            except Exception:
                pass
            raise
