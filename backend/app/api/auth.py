from __future__ import annotations

import re
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from app.core.auth import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    check_captcha_rate_limit,
    check_rate_limit,
    check_register_rate_limit,
    clear_login_failures,
    create_captcha,
    create_session_token,
    get_client_ip,
    get_request_user,
    is_auth_required,
    is_https_request,
    record_login_failure,
    record_register_attempt,
    require_admin_user,
    require_current_user,
    verify_and_consume_captcha,
)
from app.core.database import db

router = APIRouter(prefix="/auth", tags=["auth"])

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,32}$")
RESERVED_USERNAMES = {"admin", "administrator", "root", "system", "superuser"}


class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    username: str
    password: str
    display_name: str = ""
    captcha_id: str = ""
    captcha_code: str = ""
    agreed_terms: bool = False


class ChangePasswordRequest(BaseModel):
    current_password: str = ""
    new_password: str


class UserActiveUpdate(BaseModel):
    is_active: bool


def _set_auth_cookie(response: Response, request: Request, user: dict[str, Any]) -> None:
    token = create_session_token(user)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=is_https_request(request),
        path="/",
    )


@router.get("/status")
def auth_status(request: Request) -> dict[str, Any]:
    user = get_request_user(request)
    return {
        "auth_required": is_auth_required(),
        "authenticated": user is not None,
        "user": db._public_user(user) if user else None,
    }


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response) -> dict[str, Any]:
    client_ip = get_client_ip(request)
    uname = (body.username or "").strip().lower()
    rate_key = f"{client_ip}:{uname}"
    if not check_rate_limit(client_ip) or not check_rate_limit(rate_key):
        raise HTTPException(status_code=429, detail="登录尝试次数过多，请 1 分钟后再试")

    user = db.verify_user_credentials(uname, body.password or "")
    if not user:
        record_login_failure(client_ip)
        record_login_failure(rate_key)
        raise HTTPException(status_code=401, detail="用户名或密码错误（或账号已停用）")

    clear_login_failures(client_ip)
    clear_login_failures(rate_key)
    _set_auth_cookie(response, request, user)
    return {
        "authenticated": True,
        "auth_required": True,
        "user": db._public_user(user),
    }


@router.get("/captcha")
def get_register_captcha(request: Request) -> dict[str, Any]:
    client_ip = get_client_ip(request)
    if not check_captcha_rate_limit(client_ip):
        raise HTTPException(status_code=429, detail="验证码获取过于频繁，请稍后再试")
    cid, data_url, ttl = create_captcha()
    return {"captcha_id": cid, "image_data_url": data_url, "expires_in": ttl}


@router.post("/register")
def register(body: RegisterRequest, request: Request, response: Response) -> dict[str, Any]:
    client_ip = get_client_ip(request)
    if not check_register_rate_limit(client_ip):
        raise HTTPException(status_code=429, detail="注册过于频繁，请稍后再试")
    if not body.agreed_terms:
        raise HTTPException(status_code=400, detail="请先阅读并同意《用户服务协议》《隐私政策》及《数据安全声明》")
    if not verify_and_consume_captcha(body.captcha_id, body.captcha_code):
        raise HTTPException(status_code=400, detail="图形验证码错误或已过期，请点击图片刷新重试")

    uname = (body.username or "").strip().lower()
    if not USERNAME_RE.match(uname):
        raise HTTPException(status_code=400, detail="用户名需为 3~32 位字母、数字、下划线、点或连字符")
    if uname in RESERVED_USERNAMES:
        raise HTTPException(status_code=400, detail="该用户名为系统保留账号，请换一个")
    pw = body.password or ""
    if len(pw) < 6 or len(pw) > 128:
        raise HTTPException(status_code=400, detail="密码长度需为 6~128 位")
    if db.get_user_by_username(uname):
        raise HTTPException(status_code=409, detail="该用户名已被注册，请直接登录或更换用户名")

    record_register_attempt(client_ip)
    uid = f"user-{uuid.uuid4()}"
    pub_user = db.create_user(
        user_id=uid,
        username=uname,
        password=pw,
        role="user",
        display_name=(body.display_name or uname).strip()[:40],
        terms_accepted=True,
    )
    full_user = db.get_user_by_id(uid)
    assert full_user is not None
    _set_auth_cookie(response, request, full_user)
    return {
        "authenticated": True,
        "auth_required": True,
        "user": pub_user,
    }


@router.post("/logout")
def logout(response: Response) -> dict[str, Any]:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"authenticated": False, "auth_required": True, "user": None}


@router.post("/change-password")
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    response: Response,
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    if not db.verify_user_credentials(user["username"], body.current_password):
        raise HTTPException(status_code=400, detail="当前登录密码不正确")
    new_pw = (body.new_password or "").strip()
    if len(new_pw) < 6:
        raise HTTPException(status_code=400, detail="新密码长度不能少于 6 位")

    db.update_user_password(user["id"], new_pw)
    refreshed = db.get_user_by_id(user["id"])
    assert refreshed is not None
    _set_auth_cookie(response, request, refreshed)
    return {
        "updated": True,
        "auth_required": True,
        "authenticated": True,
        "user": db._public_user(refreshed),
    }


@router.get("/users")
def list_registered_users(_admin: dict[str, Any] = Depends(require_admin_user)) -> list[dict[str, Any]]:
    return db.list_users()


@router.patch("/users/{user_id}/active")
def set_user_active_status(
    user_id: str,
    body: UserActiveUpdate,
    admin: dict[str, Any] = Depends(require_admin_user),
) -> dict[str, Any]:
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="不能停用当前登录的管理员账号")
    updated = db.set_user_active(user_id, body.is_active)
    if not updated:
        raise HTTPException(status_code=404, detail="用户不存在")
    return updated
