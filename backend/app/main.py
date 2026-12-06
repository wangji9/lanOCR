from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.auth import is_request_authenticated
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
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_PUBLIC_AUTH_PATHS = {
    f"{settings.api_prefix}/auth/status",
    f"{settings.api_prefix}/auth/login",
    f"{settings.api_prefix}/auth/logout",
}


@app.middleware("http")
async def access_auth_middleware(request: Request, call_next):
    path = request.url.path
    if (
        request.method != "OPTIONS"
        and path.startswith(settings.api_prefix)
        and path not in _PUBLIC_AUTH_PATHS
        and not is_request_authenticated(request)
    ):
        return JSONResponse(status_code=401, content={"detail": "访问未授权，请先输入访问密码登录"})
    return await call_next(request)


app.include_router(api_router, prefix=settings.api_prefix)
