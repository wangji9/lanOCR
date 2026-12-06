from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from app.core.config import settings
from app.core.database import db
from app.models.schemas import (
    AIProfileOut,
    AIProfilePayload,
    AIProfileTestRequest,
    AIProfileTestResult,
    GlobalRagMessageOut,
    GlobalRagRequest,
    RagSessionCreate,
    RagSessionOut,
    RagSessionUpdate,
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


@router.get("/rag/sessions", response_model=list[RagSessionOut])
def list_rag_sessions() -> list[dict[str, Any]]:
    return db.list_rag_sessions()


@router.post("/rag/sessions", response_model=RagSessionOut)
def create_rag_session(body: RagSessionCreate) -> dict[str, Any]:
    sid = str(uuid.uuid4())
    return db.create_rag_session(
        session_id=sid,
        title=body.title or "新对话",
        scope_mode=body.scope_mode,
        document_ids=body.document_ids,
    )


@router.patch("/rag/sessions/{session_id}", response_model=RagSessionOut)
def rename_rag_session(session_id: str, body: RagSessionUpdate) -> dict[str, Any]:
    updated = db.rename_rag_session(session_id, body.title)
    if not updated:
        raise HTTPException(status_code=404, detail="对话不存在")
    return updated


@router.delete("/rag/sessions/{session_id}")
def delete_rag_session(session_id: str) -> dict[str, bool]:
    att_root = settings.upload_dir / "_rag_attachments"
    deleted = db.delete_rag_session(session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="对话不存在")
    return {"deleted": True}


@router.post("/rag/attachments")
async def upload_rag_attachments(files: list[UploadFile] = File(...)) -> list[dict[str, Any]]:
    if not files:
        raise HTTPException(status_code=400, detail="请选择要上传的图片或文档")
    att_root = settings.upload_dir / "_rag_attachments"
    att_root.mkdir(parents=True, exist_ok=True)
    max_bytes = min(40, settings.max_upload_mb) * 1024 * 1024
    results: list[dict[str, Any]] = []
    for f in files[:8]:
        orig_name = Path(f.filename or "attachment").name
        att_id = str(uuid.uuid4())
        att_dir = att_root / att_id
        att_dir.mkdir(parents=True, exist_ok=True)
        dest = att_dir / orig_name
        total = 0
        with dest.open("wb") as out:
            while True:
                chunk = await f.read(1024 * 512)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    shutil.rmtree(att_dir, ignore_errors=True)
                    raise HTTPException(status_code=413, detail=f"附件过大: {orig_name}")
                out.write(chunk)
        meta = ai_service.process_rag_attachment(att_id, orig_name, dest, f.content_type or "")
        results.append(meta)
    return results


@router.get("/rag/attachments/{att_id}/file")
def get_rag_attachment_file(att_id: str) -> FileResponse:
    att_dir = settings.upload_dir / "_rag_attachments" / att_id
    if not att_dir.exists() or not att_dir.is_dir():
        raise HTTPException(status_code=404, detail="附件不存在")
    candidates = [p for p in att_dir.iterdir() if p.is_file()]
    if not candidates:
        raise HTTPException(status_code=404, detail="附件文件缺失")
    return FileResponse(str(candidates[0]))


@router.get("/rag/history", response_model=list[GlobalRagMessageOut])
def get_rag_history(session_id: str | None = Query(default=None)) -> list[dict[str, Any]]:
    return db.list_rag_messages(session_id=session_id or None)


@router.delete("/rag/history")
def clear_rag_history(session_id: str | None = Query(default=None)) -> dict[str, bool]:
    db.clear_rag_messages(session_id=session_id or None)
    return {"cleared": True}


@router.post("/rag/chat/stream")
def stream_rag_chat(body: GlobalRagRequest) -> StreamingResponse:
    if not body.question.strip() and not body.attachments:
        raise HTTPException(status_code=400, detail="请输入提问内容或上传图片/文档附件")
    overrides = body.rag_settings.model_dump() if body.rag_settings is not None else None
    return StreamingResponse(
        ai_service.stream_global_rag(
            question=body.question or "请分析并结合馆藏文献解答我上传的附件内容",
            session_id=body.session_id,
            scope_mode=body.scope_mode,
            document_ids=body.document_ids,
            attachments=body.attachments,
            rag_overrides=overrides,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
