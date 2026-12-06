from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.auth import get_request_user
from app.core.config import settings
from app.core.log_buffer import install_log_buffer
from app.services.task_manager import task_manager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
install_log_buffer()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    install_log_buffer()
    settings.ensure_dirs()
    task_manager.start()
    yield
    task_manager.shutdown()


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)

_PUBLIC_AUTH_PATHS = {
    f"{settings.api_prefix}/auth/status",
    f"{settings.api_prefix}/auth/login",
    f"{settings.api_prefix}/auth/captcha",
    f"{settings.api_prefix}/auth/register",
    f"{settings.api_prefix}/auth/logout",
}


@app.middleware("http")
async def access_auth_middleware(request: Request, call_next):
    path = request.url.path
    if request.method != "OPTIONS" and path.startswith(settings.api_prefix) and path not in _PUBLIC_AUTH_PATHS:
        user = get_request_user(request)
        if not user:
            return JSONResponse(status_code=401, content={"detail": "访问未授权，请先登录或注册账号"})

    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return resp


app.include_router(api_router, prefix=settings.api_prefix)
