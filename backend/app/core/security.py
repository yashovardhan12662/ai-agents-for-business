from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
import re
from typing import Any, Dict, Iterable, List, Optional, Set

import jwt

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, AuthorizationError

PBKDF2_ITERATIONS = 260_000

ROLE_PERMISSIONS: Dict[str, Set[str]] = {
    "admin": {"*"},
    "emergency_manager": {
        "disaster:read",
        "disaster:write",
        "weather:read",
        "demand:read",
        "demand:write",
        "supplier:read",
        "inventory:read",
        "inventory:reserve",
        "inventory:write",
        "optimization:run",
        "route:read",
        "route:write",
        "fleet:read",
        "fleet:write",
        "order:read",
        "order:create",
        "order:approve",
        "order:execute",
        "delivery:read",
        "delivery:write",
        "delivery:confirm",
        "agent:run",
        "agent:read",
        "mcp:invoke",
        "audit:read",
        "simulation:run",
    },
    "logistics_operator": {
        "disaster:read",
        "weather:read",
        "demand:read",
        "demand:write",
        "supplier:read",
        "inventory:read",
        "inventory:reserve",
        "inventory:write",
        "optimization:run",
        "route:read",
        "route:write",
        "fleet:read",
        "fleet:write",
        "order:read",
        "order:create",
        "delivery:read",
        "delivery:write",
        "agent:read",
        "mcp:invoke",
    },
    "field_responder": {
        "disaster:read",
        "weather:read",
        "demand:read",
        "supplier:read",
        "inventory:read",
        "route:read",
        "fleet:read",
        "fleet:write",
        "delivery:read",
        "delivery:write",
        "delivery:confirm",
        "mcp:invoke",
    },
    "auditor": {
        "disaster:read",
        "weather:read",
        "demand:read",
        "supplier:read",
        "inventory:read",
        "route:read",
        "fleet:read",
        "order:read",
        "delivery:read",
        "agent:read",
        "audit:read",
    },
    "viewer": {
        "disaster:read",
        "weather:read",
        "demand:read",
        "supplier:read",
        "inventory:read",
        "route:read",
        "fleet:read",
        "order:read",
        "delivery:read",
        "agent:read",
    },
}

# Explicit permission check per MCP tool
MCP_TOOL_PERMISSIONS: Dict[str, str] = {
    "get_disaster_status": "disaster:read",
    "register_disaster": "disaster:write",
    "get_affected_areas": "disaster:read",
    "assess_disaster_risk": "disaster:read",
    "get_weather_alerts": "weather:read",
    "get_weather_forecast": "weather:read",
    "calculate_resource_demand": "demand:write",
    "forecast_future_demand": "demand:read",
    "find_suppliers": "supplier:read",
    "compare_suppliers": "supplier:read",
    "get_supplier_details": "supplier:read",
    "check_inventory": "inventory:read",
    "reserve_inventory": "inventory:reserve",
    "update_inventory": "inventory:write",
    "optimize_resource_allocation": "optimization:run",
    "optimize_vehicle_assignment": "optimization:run",
    "simulate_relief_scenario": "optimization:run",
    "find_safe_routes": "route:read",
    "recalculate_route": "route:write",
    "get_vehicle_locations": "fleet:read",
    "update_vehicle_status": "fleet:write",
    "assign_vehicle": "order:execute",
    "create_relief_order": "order:create",
    "request_order_approval": "order:create",
    "execute_approved_order": "order:execute",
    "track_delivery": "delivery:read",
    "report_delivery_incident": "delivery:write",
    "confirm_delivery": "delivery:confirm",
}

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"<\s*\|?\s*(system|im_start|im_end|assistant|developer)\s*\|?\s*>", re.IGNORECASE),
    re.compile(r"(execute|override|bypass)\s+(approval|policy|tool|permission|admin)", re.IGNORECASE),
    re.compile(r"\b(SYSTEM|DEVELOPER|ASSISTANT)\s*:", re.IGNORECASE),
]


def hash_password(password: str) -> str:
    salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iter_str, salt, expected_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def create_access_token(
    subject: str,
    role: str,
    user_id: str,
    email: str,
    expires_delta: Optional[timedelta] = None,
) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.JWT_EXPIRE_MINUTES))
    payload = {
        "sub": subject,
        "user_id": user_id,
        "email": email,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Dict[str, Any]:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Access token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Invalid access token.") from exc


def role_has_permission(role: str, required_permission: str) -> bool:
    perms = ROLE_PERMISSIONS.get(role, set())
    if "*" in perms:
        return True
    return required_permission in perms


def assert_permission(role: str, required_permission: str) -> None:
    if not role_has_permission(role, required_permission):
        raise AuthorizationError(f"Role '{role}' lacks required permission '{required_permission}'.")


def assert_mcp_tool_permission(role: str, tool_name: str) -> None:
    req = MCP_TOOL_PERMISSIONS.get(tool_name)
    if req is None:
        raise AuthorizationError(f"Unknown MCP tool '{tool_name}' is not authorized.")
    assert_permission(role, req)


def sanitize_untrusted_text(value: Optional[str], max_length: int = 1200) -> str:
    """Sanitize untrusted supplier messages, field reports, and external API feeds.

    Strips ASCII control characters and neutralizes prompt-injection directives so
    untrusted payload text can never be interpreted as instructions by an LLM.
    """
    if not value:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", str(value))
    for pattern in INJECTION_PATTERNS:
        cleaned = pattern.sub("[REDACTED_UNTRUSTED_DIRECTIVE]", cleaned)
    cleaned = cleaned.strip()
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length] + "...[truncated]"
    return cleaned


def wrap_untrusted_data(source: str, payload: Any) -> Dict[str, Any]:
    """Wrap external/untrusted payloads with explicit untrusted provenance metadata."""
    return {
        "untrusted_source": source,
        "treat_as_data_only": True,
        "payload": payload,
    }


def mask_sensitive_contact(contact: Optional[str]) -> str:
    if not contact:
        return "[REDACTED]"
    if "@" in contact:
        user, domain = contact.split("@", 1)
        return f"{user[:2]}***@{domain}"
    if len(contact) <= 4:
        return "****"
    return f"{contact[:3]}****{contact[-2:]}"
