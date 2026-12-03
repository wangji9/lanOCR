from __future__ import annotations

from fastapi import APIRouter

from app.core.config import settings
from app.core.database import db
from app.models.schemas import SystemStatus
from app.services.ocr_engine import ocr_engine
from app.services.task_manager import task_manager

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/health", response_model=SystemStatus)
def health_check() -> SystemStatus:
    connected, models = ocr_engine.check_vllm_health()
    total_docs = len(db.list_documents())
    return SystemStatus(
        status="ok",
        model_name=settings.vl_rec_api_model_name,
        pipeline_version=settings.paddle_pipeline_version,
        vllm_connected=connected,
        vllm_models=models,
        preprocess_processes=settings.preprocess_processes,
        ocr_workers=settings.ocr_workers,
        pipeline_pool_size=settings.pipeline_pool_size,
        vl_rec_max_concurrency=settings.vl_rec_max_concurrency,
        active_jobs=task_manager.active_job_count,
        total_documents=total_docs,
    )
