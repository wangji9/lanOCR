from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.core.database import db
from app.models.schemas import (
    AIProfileOut,
    AIProfilePayload,
    AIProfileTestRequest,
    AIProfileTestResult,
    GlobalRagMessageOut,
    GlobalRagRequest,
    RagSettingsPayload,
)
from app.services.ai_service import ai_service

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/profiles", response_model=list[AIProfileOut])
def list_profiles() -> list[dict[str, Any]]:
    return db.list_ai_profiles()


@router.post("/profiles", response_model=AIProfileOut)
def create_profile(body: AIProfilePayload) -> dict[str, Any]:
    if not body.name.strip() or not body.base_url.strip() or not body.model_name.strip():
        raise HTTPException(status_code=400, detail="请填写配置名称、Base URL 与模型名")
    pid = str(uuid.uuid4())
    return db.upsert_ai_profile(
        profile_id=pid,
        name=body.name,
        provider_type=body.provider_type,
        base_url=body.base_url,
        api_key=body.api_key,
        model_name=body.model_name,
        description=body.description,
    )


@router.put("/profiles/{profile_id}", response_model=AIProfileOut)
def update_profile(profile_id: str, body: AIProfilePayload) -> dict[str, Any]:
    existing = db.get_ai_profile_raw(profile_id)
    if not existing:
        raise HTTPException(status_code=404, detail="API 配置不存在")
    return db.upsert_ai_profile(
        profile_id=profile_id,
        name=body.name,
        provider_type=body.provider_type,
        base_url=body.base_url,
        api_key=body.api_key,
        model_name=body.model_name,
        description=body.description,
    )


@router.delete("/profiles/{profile_id}")
def delete_profile(profile_id: str) -> dict[str, bool]:
    if not db.delete_ai_profile(profile_id):
        raise HTTPException(status_code=404, detail="API 配置不存在")
    return {"deleted": True}


@router.post("/profiles/{profile_id}/activate")
def activate_profile(profile_id: str) -> dict[str, str]:
    if profile_id != "local":
        prof = db.get_ai_profile_raw(profile_id)
        if not prof:
            raise HTTPException(status_code=404, detail="API 配置不存在")
    db.set_setting("active_ai_profile_id", profile_id)
    runtime = ai_service.resolve_runtime_llm("general")
    return {"active_ai_profile_id": profile_id, "active_ai_label": runtime["label"]}


@router.post("/profiles/test", response_model=AIProfileTestResult)
def test_raw_profile(body: AIProfileTestRequest) -> dict[str, Any]:
    return ai_service.test_api_profile(body.base_url, body.api_key, body.model_name)


@router.post("/profiles/{profile_id}/test", response_model=AIProfileTestResult)
def test_saved_profile(profile_id: str) -> dict[str, Any]:
    if profile_id == "local":
        runtime = ai_service.resolve_runtime_llm("general")
        return ai_service.test_api_profile(runtime["base_url"], runtime["api_key"], runtime["model"])
    prof = db.get_ai_profile_raw(profile_id)
    if not prof:
        raise HTTPException(status_code=404, detail="API 配置不存在")
    res = ai_service.test_api_profile(prof["base_url"], prof["api_key"], prof["model_name"])
    db.update_ai_profile_test_status(
        profile_id,
        "ok" if res["ok"] else "error",
        "" if res["ok"] else f"{res['summary']}：{res['diagnostic_detail']}",
        res["latency_ms"],
    )
    return res


@router.get("/rag/settings", response_model=RagSettingsPayload)
def get_rag_settings() -> dict[str, Any]:
    return db.get_rag_settings()


@router.put("/rag/settings", response_model=RagSettingsPayload)
def update_rag_settings(body: RagSettingsPayload) -> dict[str, Any]:
    return db.save_rag_settings(body.model_dump())


@router.get("/rag/history", response_model=list[GlobalRagMessageOut])
def get_rag_history() -> list[dict[str, Any]]:
    return db.list_rag_messages()


@router.delete("/rag/history")
def clear_rag_history() -> dict[str, bool]:
    db.clear_rag_messages()
    return {"cleared": True}


@router.post("/rag/chat/stream")
def stream_rag_chat(body: GlobalRagRequest) -> StreamingResponse:
    if not body.question.strip():
        raise HTTPException(status_code=400, detail="请输入检索或提问内容")
    overrides = body.rag_settings.model_dump() if body.rag_settings is not None else None
    return StreamingResponse(
        ai_service.stream_global_rag(
            question=body.question,
            scope_mode=body.scope_mode,
            document_ids=body.document_ids,
            rag_overrides=overrides,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
