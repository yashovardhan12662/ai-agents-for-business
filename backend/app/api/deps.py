from dataclasses import dataclass
from typing import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.exceptions import AuthenticationError
from app.core.security import assert_permission, decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class CurrentUser:
    user_id: str
    email: str
    role: str


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    if not credentials or not credentials.credentials:
        raise AuthenticationError("Missing Bearer authentication token.")
    claims = decode_access_token(credentials.credentials)
    return CurrentUser(
        user_id=str(claims.get("user_id", claims.get("sub"))),
        email=str(claims.get("email", claims.get("sub", ""))),
        role=str(claims.get("role", "viewer")),
    )


def require_permission(permission: str) -> Callable[[CurrentUser], CurrentUser]:
    async def _checker(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        assert_permission(user.role, permission)
        return user

    return _checker
