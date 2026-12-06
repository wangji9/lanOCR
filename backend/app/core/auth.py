from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from typing import Any

from fastapi import Depends, HTTPException, Request

from app.core.database import db, hash_password, verify_password_hash

SESSION_COOKIE_NAME = "lanocr_session"
SESSION_TTL_SECONDS = 7 * 24 * 3600

_rate_lock = threading.Lock()
_login_failures: dict[str, list[float]] = {}
_register_attempts: dict[str, list[float]] = {}


def _get_signing_secret() -> bytes:
    sec = db.get_setting("auth_session_secret", "")
    if not sec:
        sec = secrets.token_hex(32)
        db.set_setting("auth_session_secret", sec)
    return sec.encode("utf-8")


def is_auth_required() -> bool:
    return True


def _pw_version_tag(user: dict[str, Any]) -> str:
    pw_h = str(user.get("password_hash") or "")
    return hashlib.sha256(pw_h.encode("utf-8")).hexdigest()[:12]


def create_session_token(user: dict[str, Any]) -> str:
    payload = json.dumps(
        {
            "uid": user["id"],
            "role": user.get("role", "user"),
            "ver": _pw_version_tag(user),
            "exp": int(time.time()) + SESSION_TTL_SECONDS,
            "n": secrets.token_hex(8),
        },
        separators=(",", ":"),
    )
    b64 = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii")
    sig = hmac.new(_get_signing_secret(), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_session_token(token: str | None) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    b64, sig = token.rsplit(".", 1)
    expected = hmac.new(_get_signing_secret(), b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
        if int(data.get("exp", 0)) <= int(time.time()):
            return None
        uid = str(data.get("uid") or "")
        if not uid:
            return None
        user = db.get_user_by_id(uid)
        if not user or not bool(user.get("is_active", 1)):
            return None
        if not hmac.compare_digest(str(data.get("ver") or ""), _pw_version_tag(user)):
            return None
        return user
    except Exception:
        return None


def extract_request_token(request: Request) -> str:
    cookie_tok = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_tok:
        return cookie_tok
    auth_hdr = request.headers.get("Authorization", "")
    if auth_hdr.lower().startswith("bearer "):
        return auth_hdr[7:].strip()
    return request.headers.get("X-Access-Token", "").strip()


def get_request_user(request: Request) -> dict[str, Any] | None:
    cached = getattr(request.state, "current_user", None)
    if isinstance(cached, dict) and cached.get("id"):
        return cached
    user = verify_session_token(extract_request_token(request))
    if user is not None:
        request.state.current_user = user
    return user


def is_request_authenticated(request: Request) -> bool:
    return get_request_user(request) is not None


def require_current_user(request: Request) -> dict[str, Any]:
    user = get_request_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="访问未授权，请先登录或注册账号")
    return user


def require_admin_user(user: dict[str, Any] = Depends(require_current_user)) -> dict[str, Any]:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅系统管理员有权限访问或修改系统模型与显存设置")
    return user


def is_https_request(request: Request) -> bool:
    proto = (request.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
    if proto == "https":
        return True
    return request.url.scheme == "https"


def get_client_ip(request: Request) -> str:
    return (
        request.headers.get("CF-Connecting-IP")
        or request.headers.get("X-Real-IP")
        or (request.client.host if request.client else "unknown")
    )


def check_rate_limit(client_ip: str) -> bool:
    now = time.monotonic()
    with _rate_lock:
        hist = [ts for ts in _login_failures.get(client_ip, []) if now - ts < 60.0]
        _login_failures[client_ip] = hist
        return len(hist) < 10


def record_login_failure(client_ip: str) -> None:
    now = time.monotonic()
    with _rate_lock:
        hist = [ts for ts in _login_failures.get(client_ip, []) if now - ts < 60.0]
        hist.append(now)
        _login_failures[client_ip] = hist


def clear_login_failures(client_ip: str) -> None:
    with _rate_lock:
        _login_failures.pop(client_ip, None)


def check_register_rate_limit(client_ip: str) -> bool:
    now = time.monotonic()
    with _rate_lock:
        hist = [ts for ts in _register_attempts.get(client_ip, []) if now - ts < 600.0]
        _register_attempts[client_ip] = hist
        return len(hist) < 8


def record_register_attempt(client_ip: str) -> None:
    now = time.monotonic()
    with _rate_lock:
        hist = [ts for ts in _register_attempts.get(client_ip, []) if now - ts < 600.0]
        hist.append(now)
        _register_attempts[client_ip] = hist


__all__ = [
    "SESSION_COOKIE_NAME",
    "SESSION_TTL_SECONDS",
    "hash_password",
    "verify_password_hash",
    "is_auth_required",
    "create_session_token",
    "verify_session_token",
    "get_request_user",
    "is_request_authenticated",
    "require_current_user",
    "require_admin_user",
    "is_https_request",
    "get_client_ip",
    "check_rate_limit",
    "record_login_failure",
    "clear_login_failures",
    "check_register_rate_limit",
    "record_register_attempt",
]
