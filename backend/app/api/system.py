from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.core.auth import require_admin_user, require_current_user
from app.core.config import settings
from app.core.database import db
from app.core.log_buffer import log_buffer
from app.models.schemas import AppPrefsUpdate, SystemLogsOut, SystemStatus, VramOverviewOut, VramReleaseOut
from app.services import gpu_monitor, tunnel_manager
from app.services.ai_service import ai_service
from app.services.ocr_engine import is_paddle_cuda_available, ocr_engine
from app.services.task_manager import task_manager

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/health", response_model=SystemStatus)
def health_check(user: dict[str, Any] = Depends(require_current_user)) -> SystemStatus:
    connected, models = ocr_engine.check_vllm_health()
    llm_ok, llm_model = ai_service.check_llm_health()
    trans_rt = ai_service.resolve_runtime_llm("translate")
    gen_rt = ai_service.resolve_runtime_llm("general")
    total_docs = len(db.list_documents(owner_id=user["id"]))
    auto_rel = db.get_setting("auto_release_vram", "true") == "true"
    idle_sec = int(db.get_setting("vram_idle_seconds", str(settings.vram_idle_release_seconds)) or settings.vram_idle_release_seconds)
    is_admin = user.get("role") == "admin"
    return SystemStatus(
        status="ok",
        model_name=settings.vl_rec_api_model_name,
        pipeline_version=settings.paddle_pipeline_version,
        vllm_connected=connected,
        vllm_models=models if is_admin else [],
        llm_connected=llm_ok,
        llm_model=llm_model,
        translate_model=trans_rt["model"],
        active_ai_profile_id=gen_rt["profile_id"] if is_admin else "",
        active_ai_label=gen_rt["label"] if is_admin else "智能多语种引擎",
        paddle_cuda=is_paddle_cuda_available() if is_admin else False,
        vram_sleeping=ocr_engine.is_vram_sleeping(),
        auto_release_vram=auto_rel,
        vram_idle_seconds=idle_sec,
        preprocess_processes=settings.preprocess_processes if is_admin else 1,
        ocr_workers=settings.ocr_workers if is_admin else 1,
        pipeline_pool_size=settings.pipeline_pool_size if is_admin else 1,
        vl_rec_max_concurrency=settings.vl_rec_max_concurrency if is_admin else 1,
        active_jobs=task_manager.active_job_count if is_admin else 0,
        total_documents=total_docs,
    )


@router.patch("/preferences", response_model=SystemStatus)
def update_preferences(
    body: AppPrefsUpdate,
    admin: dict[str, Any] = Depends(require_admin_user),
) -> SystemStatus:
    if body.active_ai_profile_id is not None:
        db.set_setting("active_ai_profile_id", body.active_ai_profile_id)
    if body.auto_release_vram is not None:
        db.set_setting("auto_release_vram", "true" if body.auto_release_vram else "false")
    if body.vram_idle_seconds is not None:
        val = max(30, min(3600, int(body.vram_idle_seconds)))
        db.set_setting("vram_idle_seconds", str(val))
    return health_check(user=admin)


@router.get("/vram", response_model=VramOverviewOut)
def get_vram_status(_admin: dict[str, Any] = Depends(require_admin_user)) -> dict[str, object]:
    return gpu_monitor.collect_project_vram_status(ocr_engine.active_worker_pids())


@router.post("/release-vram", response_model=VramReleaseOut)
def release_vram(
    scope: str = Query("all", pattern="^(all|vllm|layout|ollama)$"),
    _admin: dict[str, Any] = Depends(require_admin_user),
) -> dict[str, object]:
    return task_manager.release_all_vram(scope=scope)


@router.post("/wake-vllm", response_model=SystemStatus)
def wake_vllm(admin: dict[str, Any] = Depends(require_admin_user)) -> SystemStatus:
    ocr_engine.ensure_vllm_awake()
    return health_check(user=admin)


@router.post("/client-disconnect")
def client_disconnect(_user: dict[str, Any] = Depends(require_current_user)) -> dict[str, bool]:
    task_manager.schedule_disconnect_release(15.0)
    return {"scheduled": True}


class TunnelUpdateRequest(BaseModel):
    cf_tunnel_token: str | None = None
    custom_domain: str | None = None


@router.get("/tunnel")
def get_tunnel(_admin: dict[str, Any] = Depends(require_admin_user)) -> dict[str, object]:
    return tunnel_manager.get_tunnel_status()


@router.post("/tunnel")
def update_tunnel(
    body: TunnelUpdateRequest,
    _admin: dict[str, Any] = Depends(require_admin_user),
) -> dict[str, object]:
    try:
        return tunnel_manager.reconfigure_tunnel(
            cf_token=body.cf_tunnel_token,
            custom_domain=body.custom_domain,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/logs", response_model=SystemLogsOut)
def get_system_logs(
    limit: int = Query(200, ge=1, le=800),
    level: str = Query("ALL"),
    q: str = Query(""),
    _admin: dict[str, Any] = Depends(require_admin_user),
) -> dict[str, object]:
    entries, total = log_buffer.query(limit=limit, level=level, q=q)
    docs = sorted(db.list_documents(), key=lambda d: d.get("updated_at", ""), reverse=True)[:30]
    task_records = [
        {
            "id": d["id"],
            "filename": d["filename"],
            "status": d.get("status", ""),
            "stage": d.get("stage", ""),
            "page_count": d.get("page_count", 0),
            "processed_pages": d.get("processed_pages", 0),
            "translation_status": d.get("translation_status", "none"),
            "error_message": d.get("error_message", ""),
            "updated_at": d.get("updated_at", ""),
        }
        for d in docs
    ]
    return {
        "entries": entries,
        "total_buffered": total,
        "task_records": task_records,
    }


@router.delete("/logs")
def clear_system_logs(_admin: dict[str, Any] = Depends(require_admin_user)) -> dict[str, int]:
    return {"cleared": log_buffer.clear()}
