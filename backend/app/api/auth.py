from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from app.core.auth import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    check_rate_limit,
    clear_login_failures,
    create_session_token,
    is_auth_required,
    is_request_authenticated,
    record_login_failure,
    set_access_password,
    verify_access_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str = ""
    new_password: str


@router.get("/status")
def auth_status(request: Request) -> dict[str, bool]:
    return {
        "auth_required": is_auth_required(),
        "authenticated": is_request_authenticated(request),
    }


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response) -> dict[str, bool]:
    client_ip = request.headers.get("CF-Connecting-IP") or request.headers.get("X-Real-IP") or (request.client.host if request.client else "unknown")
    if not check_rate_limit(client_ip):
        raise HTTPException(status_code=429, detail="密码错误次数过多，请 1 分钟后再试")

    if is_auth_required() and not verify_access_password(body.password):
        record_login_failure(client_ip)
        raise HTTPException(status_code=401, detail="访问密码错误，请重新输入")

    clear_login_failures(client_ip)
    token = create_session_token()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return {"authenticated": True, "auth_required": is_auth_required()}


@router.post("/logout")
def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"authenticated": False, "auth_required": is_auth_required()}


@router.post("/change-password")
def change_password(body: ChangePasswordRequest, request: Request, response: Response) -> dict[str, bool]:
    if not is_request_authenticated(request):
        raise HTTPException(status_code=401, detail="请先登录")
    if is_auth_required() and not verify_access_password(body.current_password):
        raise HTTPException(status_code=400, detail="当前访问密码不正确")
    new_pw = (body.new_password or "").strip()
    if len(new_pw) < 4:
        raise HTTPException(status_code=400, detail="新密码长度不能少于 4 位")

    set_access_password(new_pw)
    token = create_session_token()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return {"updated": True, "auth_required": True, "authenticated": True}
