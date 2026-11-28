"""注册 / 登录 / 登出 / 当前用户。JWT 走 httpOnly Cookie，同时兼容 Bearer。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..deps import get_current_user, get_db, get_settings
from ..envelope import APIError, ok
from ..models import User
from ..schemas import LoginRequest, RegisterRequest
from ..security import (
    clear_auth_cookie,
    create_access_token,
    hash_password,
    set_auth_cookie,
    verify_password,
)
from ..serializers import user_out

router = APIRouter(prefix="/auth", tags=["auth"])


def _auth_response(user: User, settings: Settings) -> JSONResponse:
    token = create_access_token(user.id, user.role, settings)
    response = JSONResponse(ok(user_out(user)))
    set_auth_cookie(response, token, settings)
    return response


@router.post("/register")
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    if db.scalar(select(User).where(User.account == payload.account)) is not None:
        raise APIError(40901, "account already exists")
    user = User(
        id=payload.account,
        account=payload.account,
        name=payload.name or payload.account,
        role=payload.role,
        detail=payload.detail or ("需求方" if payload.role == "buyer" else "供给方"),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _auth_response(user, settings)


@router.post("/login")
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    user = db.scalar(select(User).where(User.account == payload.account))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise APIError(40101, "invalid account or password")
    return _auth_response(user, settings)


@router.post("/logout")
def logout(settings: Settings = Depends(get_settings)):
    response = JSONResponse(ok(None))
    clear_auth_cookie(response, settings)
    return response


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return ok(user_out(user))
