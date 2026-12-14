from fastapi import Header, HTTPException, status

from app.config import settings


def require_manager(x_manager_key: str = Header(default="")) -> str:
    if not settings.manager_api_key or x_manager_key != settings.manager_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid X-Manager-Key header is required.",
            headers={"WWW-Authenticate": "ManagerKey"},
        )
    return "Manager"
