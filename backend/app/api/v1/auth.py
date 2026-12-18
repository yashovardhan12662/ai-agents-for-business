from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser, get_current_user, require_permission
from app.core.security import ROLE_PERMISSIONS
from app.database.session import get_db
from app.models.users_roles import Role
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.services.auth_service import authenticate_user, list_users, register_user

router = APIRouter(prefix="/auth", tags=["Authentication & RBAC"])


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await authenticate_user(db, email=payload.email, password=payload.password)
    await db.commit()
    return result


@router.post("/register", response_model=UserOut)
async def register(
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
    _admin: CurrentUser = Depends(require_permission("*")),
):
    user = await register_user(
        db,
        email=payload.email,
        full_name=payload.full_name,
        password=payload.password,
        role_name=payload.role_name,
        organization=payload.organization,
    )
    await db.commit()
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role_name=user.role_name,
        organization=user.organization,
        is_active=user.is_active,
        permissions=sorted(list(ROLE_PERMISSIONS.get(user.role_name, set()))),
        last_login_at=user.last_login_at,
    )


@router.get("/me", response_model=UserOut)
async def get_me(user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    users = await list_users(db)
    found = next((u for u in users if u.id == user.user_id), None)
    return UserOut(
        id=user.user_id,
        email=user.email,
        full_name=found.full_name if found else user.email,
        role_name=user.role,
        organization=found.organization if found else "RESQGRID Command",
        is_active=True,
        permissions=sorted(list(ROLE_PERMISSIONS.get(user.role, set()))),
        last_login_at=found.last_login_at if found else None,
    )


@router.get("/users")
async def get_users(
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(require_permission("audit:read")),
):
    users = await list_users(db)
    return [
        {
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role_name": u.role_name,
            "organization": u.organization,
            "is_active": u.is_active,
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        }
        for u in users
    ]


@router.get("/roles")
async def get_roles(
    db: AsyncSession = Depends(get_db),
    _user: CurrentUser = Depends(get_current_user),
):
    roles = list((await db.execute(select(Role))).scalars().all())
    return [{"id": r.id, "name": r.name, "description": r.description, "permissions": r.permissions} for r in roles]
