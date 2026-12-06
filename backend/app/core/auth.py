from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time

from fastapi import Request

from app.core.config import settings
from app.core.database import db

SESSION_COOKIE_NAME = "lanocr_session"
SESSION_TTL_SECONDS = 7 * 24 * 3600

_rate_lock = threading.Lock()
_login_failures: dict[str, list[float]] = {}


def _get_signing_secret() -> bytes:
    sec = db.get_setting("auth_session_secret", "")
    if not sec:
        sec = secrets.token_hex(32)
        db.set_setting("auth_session_secret", sec)
    return sec.encode("utf-8")


def hash_password(password: str, salt: str | None = None) -> str:
    salt_val = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt_val}${base64.urlsafe_b64encode(dk).decode('ascii')}"


def verify_password_hash(password: str, stored: str) -> bool:
    parts = (stored or "").split("$", 2)
    if len(parts) != 3 or parts[0] != "pbkdf2_sha256":
        return False
    _, salt_val, expected = parts
    computed = hash_password(password, salt=salt_val).split("$", 2)[2]
    return hmac.compare_digest(computed, expected)


def is_auth_required() -> bool:
    if db.get_setting("auth_password_hash", ""):
        return True
    return bool((settings.access_password or "").strip())


def verify_access_password(candidate: str) -> bool:
    if not candidate:
        return False
    stored_hash = db.get_setting("auth_password_hash", "")
    if stored_hash:
        return verify_password_hash(candidate, stored_hash)
    env_pw = (settings.access_password or "").strip()
    if not env_pw:
        return True
    return hmac.compare_digest(candidate, env_pw)


def set_access_password(new_password: str) -> None:
    db.set_setting("auth_password_hash", hash_password(new_password))


def create_session_token() -> str:
    payload = json.dumps({"exp": int(time.time()) + SESSION_TTL_SECONDS, "n": secrets.token_hex(8)}, separators=(",", ":"))
    b64 = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii")
    sig = hmac.new(_get_signing_secret(), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_session_token(token: str | None) -> bool:
    if not token or "." not in token:
        return False
    b64, sig = token.rsplit(".", 1)
    expected = hmac.new(_get_signing_secret(), b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return False
    try:
        data = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
        return int(data.get("exp", 0)) > int(time.time())
    except Exception:
        return False


def extract_request_token(request: Request) -> str:
    cookie_tok = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_tok:
        return cookie_tok
    auth_hdr = request.headers.get("Authorization", "")
    if auth_hdr.lower().startswith("bearer "):
        return auth_hdr[7:].strip()
    return request.headers.get("X-Access-Token", "").strip()


def is_request_authenticated(request: Request) -> bool:
    if not is_auth_required():
        return True
    return verify_session_token(extract_request_token(request))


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
