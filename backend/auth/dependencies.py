from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.auth.jwt import decode_access_token
from backend.auth.users import DEMO_USERS
from backend.config import Settings, get_settings
from backend.models.schemas import UserContext


bearer_scheme = HTTPBearer(auto_error=True)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> UserContext:
    payload = decode_access_token(credentials.credentials, settings)
    username = str(payload["sub"])
    demo_user = DEMO_USERS.get(username)
    display_name = demo_user.display_name if demo_user else username
    return UserContext(
        username=username,
        role=str(payload["role"]),
        department=str(payload["department"]),
        display_name=display_name,
    )
