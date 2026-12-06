from __future__ import annotations

from fastapi import APIRouter

from app.api.ai import router as ai_router
from app.api.auth import router as auth_router
from app.api.batches import router as batches_router
from app.api.documents import router as documents_router
from app.api.exports import router as exports_router
from app.api.system import router as system_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(system_router)
api_router.include_router(documents_router)
api_router.include_router(batches_router)
api_router.include_router(exports_router)
api_router.include_router(ai_router)
