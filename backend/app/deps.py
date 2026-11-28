"""依赖注入：数据库会话、配置与当前登录用户。"""

from __future__ import annotations

from typing import Generator

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from .config import Settings
from .envelope import APIError
from .models import User
from .security import decode_token


def get_db(request: Request) -> Generator[Session, None, None]:
    session = request.app.state.db.session()
    try:
        yield session
    finally:
        session.close()


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def _extract_token(request: Request, settings: Settings) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        token = header[7:].strip()
        if token:
            return token
    return request.cookies.get(settings.cookie_name)


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    token = _extract_token(request, settings)
    if not token:
        raise APIError(40101, "not authenticated")
    payload = decode_token(token, settings)
    if not payload or not payload.get("sub"):
        raise APIError(40101, "invalid or expired token")
    user = db.get(User, payload["sub"])
    if user is None:
        raise APIError(40101, "user not found")
    return user


def require_role(user: User, role: str) -> None:
    if user.role != role:
        raise APIError(40301, f"requires {role} role")


def require_buyer(user: User) -> None:
    require_role(user, "buyer")


def require_supplier(user: User) -> None:
    require_role(user, "supplier")
