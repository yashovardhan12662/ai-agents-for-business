from datetime import datetime, timezone
from typing import Dict, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, AuthorizationError, ValidationError
from app.core.security import ROLE_PERMISSIONS, create_access_token, hash_password, verify_password
from app.models.users_roles import Role, User
from app.services.audit_service import record_audit_log


DEFAULT_ROLES: Dict[str, str] = {
    "admin": "Full platform administrator with RBAC and system configuration privileges.",
    "emergency_manager": "Approves relief procurement, dispatches, and coordinates multi-agent responses.",
    "logistics_operator": "Manages inventory, warehouses, supplier matching, and draft orders.",
    "field_responder": "Reports field incidents, updates vehicle status, and confirms camp deliveries.",
    "auditor": "Read-only compliance and MCP tool log auditor.",
    "viewer": "Read-only operational dashboard observer.",
}


async def ensure_roles_seeded(db: AsyncSession) -> Dict[str, Role]:
    result = await db.execute(select(Role))
    existing = {r.name: r for r in result.scalars().all()}
    for name, desc in DEFAULT_ROLES.items():
        if name not in existing:
            role = Role(
                name=name,
                description=desc,
                permissions=sorted(list(ROLE_PERMISSIONS.get(name, set()))),
            )
            db.add(role)
            existing[name] = role
    await db.flush()
    return existing


async def register_user(
    db: AsyncSession,
    email: str,
    full_name: str,
    password: str,
    role_name: str = "viewer",
    organization: str = "RESQGRID Command",
) -> User:
    roles = await ensure_roles_seeded(db)
    if role_name not in roles:
        raise ValidationError(f"Invalid role '{role_name}'.")
    existing = await db.execute(select(User).where(User.email == email.lower()))
    if existing.scalar_one_or_none():
        raise ValidationError(f"User with email '{email}' already exists.")

    user = User(
        email=email.lower(),
        full_name=full_name,
        password_hash=hash_password(password),
        role_id=roles[role_name].id,
        role_name=role_name,
        organization=organization,
        is_active=True,
    )
    db.add(user)
    await db.flush()
    await record_audit_log(
        db,
        actor_id=user.id,
        actor_role=user.role_name,
        action="user.registered",
        resource_type="user",
        resource_id=user.id,
        details={"email": user.email, "role": user.role_name},
    )
    return user


async def authenticate_user(db: AsyncSession, email: str, password: str) -> dict:
    result = await db.execute(select(User).where(User.email == email.lower()))
    user = result.scalar_one_or_none()
    if not user or not verify_password(password, user.password_hash):
        raise AuthenticationError("Invalid email or password.")
    if not user.is_active:
        raise AuthorizationError("User account is deactivated.")

    user.last_login_at = datetime.now(timezone.utc)
    await db.flush()

    settings = get_settings()
    token = create_access_token(
        subject=user.email,
        role=user.role_name,
        user_id=user.id,
        email=user.email,
    )
    await record_audit_log(
        db,
        actor_id=user.id,
        actor_role=user.role_name,
        action="user.login",
        resource_type="user",
        resource_id=user.id,
        details={"email": user.email},
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": settings.JWT_EXPIRE_MINUTES,
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role_name": user.role_name,
            "organization": user.organization,
            "is_active": user.is_active,
            "permissions": sorted(list(ROLE_PERMISSIONS.get(user.role_name, set()))),
            "last_login_at": user.last_login_at,
        },
    }


async def list_users(db: AsyncSession) -> List[User]:
    res = await db.execute(select(User).order_by(User.created_at.asc()))
    return list(res.scalars().all())
