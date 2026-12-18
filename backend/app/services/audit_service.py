import logging
from typing import Any, Dict, Optional

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import sanitize_untrusted_text
from app.models.telemetry_audit import AuditLog, MCPToolLog, Notification

logger = logging.getLogger("resqgrid.audit")


async def record_audit_log(
    db: AsyncSession,
    actor_id: str,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str,
    details: Optional[Dict[str, Any]] = None,
    actor_type: str = "user",
    ip_address: str = "internal",
) -> AuditLog:
    entry = AuditLog(
        actor_id=actor_id,
        actor_role=actor_role,
        actor_type=actor_type,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    await db.flush()
    return entry


async def record_mcp_tool_log(
    db: AsyncSession,
    tool_name: str,
    caller_agent: str,
    caller_user_id: str,
    caller_role: str,
    request_params: Dict[str, Any],
    response_summary: Dict[str, Any],
    status: str = "success",
    error_message: Optional[str] = None,
    duration_ms: int = 0,
) -> MCPToolLog:
    entry = MCPToolLog(
        tool_name=tool_name,
        caller_agent=caller_agent,
        caller_user_id=caller_user_id,
        caller_role=caller_role,
        request_params=request_params,
        response_summary=response_summary,
        status=status,
        error_message=error_message,
        duration_ms=duration_ms,
    )
    db.add(entry)
    await db.flush()
    return entry


async def send_notification(
    db: AsyncSession,
    recipient: str,
    title: str,
    message: str,
    severity: str = "info",
    entity_type: Optional[str] = None,
    entity_id: Optional[str] = None,
    channel: Optional[str] = None,
) -> Notification:
    settings = get_settings()
    chosen_channel = channel or settings.NOTIFICATION_PROVIDER
    safe_title = sanitize_untrusted_text(title, max_length=180)
    safe_message = sanitize_untrusted_text(message, max_length=1000)

    status = "sent"
    if chosen_channel == "webhook" and settings.NOTIFICATION_WEBHOOK_URL:
        try:
            async with httpx.AsyncClient(timeout=settings.EXTERNAL_API_TIMEOUT_SECONDS) as client:
                resp = await client.post(
                    settings.NOTIFICATION_WEBHOOK_URL,
                    json={"recipient": recipient, "severity": severity, "title": safe_title, "message": safe_message},
                )
                status = "delivered" if resp.status_code < 400 else "failed"
        except Exception as exc:
            logger.warning("Notification webhook failed, recorded locally: %s", exc)
            status = "fallback_logged"
    else:
        logger.info("[NOTIFICATION:%s] (%s) %s -> %s: %s", chosen_channel, severity, recipient, safe_title, safe_message)

    note = Notification(
        channel=chosen_channel,
        recipient=recipient,
        severity=severity,
        title=safe_title,
        message=safe_message,
        entity_type=entity_type,
        entity_id=entity_id,
        delivery_status=status,
    )
    db.add(note)
    await db.flush()
    return note
