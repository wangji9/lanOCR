from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
import uuid
from typing import Any

from fastapi import Depends, HTTPException, Request

from app.core.database import db, hash_password, verify_password_hash

SESSION_COOKIE_NAME = "lanocr_session"
SESSION_TTL_SECONDS = 7 * 24 * 3600

_rate_lock = threading.Lock()
_login_failures: dict[str, list[float]] = {}
_register_attempts: dict[str, list[float]] = {}
_captcha_lock = threading.Lock()
_captchas: dict[str, tuple[str, float]] = {}
_captcha_fetches: dict[str, list[float]] = {}
CAPTCHA_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
CAPTCHA_TTL_SECONDS = 300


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


def check_captcha_rate_limit(client_ip: str) -> bool:
    now = time.monotonic()
    with _rate_lock:
        hist = [ts for ts in _captcha_fetches.get(client_ip, []) if now - ts < 60.0]
        if len(hist) >= 30:
            _captcha_fetches[client_ip] = hist
            return False
        hist.append(now)
        _captcha_fetches[client_ip] = hist
        return True


def create_captcha() -> tuple[str, str, int]:
    """Generate a single-use 5-char alphanumeric distorted SVG captcha."""
    code = "".join(secrets.choice(CAPTCHA_ALPHABET) for _ in range(5))
    cid = str(uuid.uuid4())
    now = time.monotonic()
    with _captcha_lock:
        expired = [k for k, (_v, exp) in _captchas.items() if exp <= now]
        for k in expired:
            _captchas.pop(k, None)
        if len(_captchas) > 2000:
            _captchas.clear()
        _captchas[cid] = (code, now + CAPTCHA_TTL_SECONDS)

    palette = ["#1e3a8a", "#312e81", "#0f766e", "#1d4ed8", "#4338ca", "#7c2d12"]
    chars_svg: list[str] = []
    for idx, ch in enumerate(code):
        x = 18 + idx * 27 + secrets.randbelow(5) - 2
        y = 32 + secrets.randbelow(7) - 3
        rot = secrets.randbelow(36) - 18
        col = secrets.choice(palette)
        chars_svg.append(
            f'<text x="{x}" y="{y}" fill="{col}" font-family="monospace, sans-serif" '
            f'font-size="24" font-weight="800" transform="rotate({rot} {x} {y})">{ch}</text>'
        )

    lines_svg: list[str] = []
    for _ in range(5):
        x1 = secrets.randbelow(30)
        y1 = secrets.randbelow(48)
        cx = 40 + secrets.randbelow(76)
        cy = secrets.randbelow(48)
        x2 = 126 + secrets.randbelow(30)
        y2 = secrets.randbelow(48)
        col = secrets.choice(["#94a3b8", "#64748b", "#93c5fd", "#a5b4fc"])
        lines_svg.append(
            f'<path d="M {x1} {y1} Q {cx} {cy} {x2} {y2}" stroke="{col}" stroke-width="1.4" fill="none" opacity="0.65"/>'
        )

    dots_svg: list[str] = []
    for _ in range(22):
        dx = secrets.randbelow(152) + 2
        dy = secrets.randbelow(44) + 2
        dr = 1 + secrets.randbelow(2)
        col = secrets.choice(["#94a3b8", "#cbd5e1", "#818cf8"])
        dots_svg.append(f'<circle cx="{dx}" cy="{dy}" r="{dr}" fill="{col}" opacity="0.7"/>')

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="156" height="48" viewBox="0 0 156 48">'
        '<defs><linearGradient id="cg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#f8fafc"/><stop offset="100%" stop-color="#e2e8f0"/></linearGradient></defs>'
        '<rect width="156" height="48" rx="8" fill="url(#cg)"/>'
        + "".join(dots_svg)
        + "".join(lines_svg)
        + "".join(chars_svg)
        + "</svg>"
    )
    b64_svg = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return cid, f"data:image/svg+xml;base64,{b64_svg}", CAPTCHA_TTL_SECONDS


def verify_and_consume_captcha(captcha_id: str, code: str) -> bool:
    cid = (captcha_id or "").strip()
    cand = (code or "").strip().upper()
    if not cid or not cand:
        return False
    now = time.monotonic()
    with _captcha_lock:
        entry = _captchas.pop(cid, None)
    if not entry:
        return False
    expected, exp = entry
    if exp <= now:
        return False
    return hmac.compare_digest(cand, expected)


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
    "check_captcha_rate_limit",
    "create_captcha",
    "verify_and_consume_captcha",
]
