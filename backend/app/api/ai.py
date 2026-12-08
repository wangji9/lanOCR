from __future__ import annotations

import json
import queue
import shutil
import threading
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from app.core.auth import require_admin_user, require_current_user
from app.core.config import settings
from app.core.database import db
from app.models.schemas import (
    AIProfileOut,
    AIProfilePayload,
    AIProfileTestRequest,
    AIProfileTestResult,
    GlobalRagMessageOut,
    GlobalRagRequest,
    LibraryKgSyncRequest,
    OntologyPayload,
    RagSessionCreate,
    RagSessionOut,
    RagSessionUpdate,
    RagSettingsPayload,
)
from app.services.ai_service import ai_service
from app.services.kg_service import kg_service
from app.services import liaozhai_service

router = APIRouter(prefix="/ai", tags=["ai"])


# --- Admin-Only AI Engine Profiles ---
@router.get("/profiles", response_model=list[AIProfileOut])
def list_profiles(_admin: dict[str, Any] = Depends(require_admin_user)) -> list[dict[str, Any]]:
    return db.list_ai_profiles()


@router.post("/profiles", response_model=AIProfileOut)
def create_profile(body: AIProfilePayload, _admin: dict[str, Any] = Depends(require_admin_user)) -> dict[str, Any]:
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
def update_profile(
    profile_id: str,
    body: AIProfilePayload,
    _admin: dict[str, Any] = Depends(require_admin_user),
) -> dict[str, Any]:
    if not db.get_ai_profile_raw(profile_id):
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
def delete_profile(profile_id: str, _admin: dict[str, Any] = Depends(require_admin_user)) -> dict[str, str]:
    if not db.delete_ai_profile(profile_id):
        raise HTTPException(status_code=404, detail="API 配置不存在")
    return {"deleted": profile_id}


@router.post("/profiles/{profile_id}/activate")
def activate_profile(profile_id: str, _admin: dict[str, Any] = Depends(require_admin_user)) -> dict[str, str]:
    if profile_id != "local" and not db.get_ai_profile_raw(profile_id):
        raise HTTPException(status_code=404, detail="API 配置不存在")
    db.set_setting("active_ai_profile_id", profile_id)
    rt = ai_service.resolve_runtime_llm("general")
    return {"active_ai_profile_id": rt["profile_id"], "active_ai_label": rt["label"]}


@router.post("/profiles/test", response_model=AIProfileTestResult)
def test_profile_raw(body: AIProfileTestRequest, _admin: dict[str, Any] = Depends(require_admin_user)) -> dict[str, Any]:
    return ai_service.test_external_connection(body.base_url, body.api_key, body.model_name)


@router.post("/profiles/{profile_id}/test", response_model=AIProfileTestResult)
def test_profile_saved(profile_id: str, _admin: dict[str, Any] = Depends(require_admin_user)) -> dict[str, Any]:
    raw = db.get_ai_profile_raw(profile_id)
    if not raw:
        raise HTTPException(status_code=404, detail="API 配置不存在")
    res = ai_service.test_external_connection(raw["base_url"], raw["api_key"], raw["model_name"])
    db.update_ai_profile_test_status(
        profile_id,
        "ok" if res["ok"] else "error",
        "" if res["ok"] else f"{res['summary']}：{res['diagnostic_detail']}",
        res["latency_ms"],
    )
    return res


# --- Per-User Isolated Global RAG Sessions, Attachments & Settings ---
@router.get("/rag/settings", response_model=RagSettingsPayload)
def get_rag_settings(user: dict[str, Any] = Depends(require_current_user)) -> dict[str, Any]:
    return db.get_rag_settings(user_id=user["id"])


@router.put("/rag/settings", response_model=RagSettingsPayload)
def update_rag_settings(
    body: RagSettingsPayload,
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    return db.save_rag_settings(body.model_dump(), user_id=user["id"])


@router.get("/rag/sessions", response_model=list[RagSessionOut])
def list_rag_sessions(user: dict[str, Any] = Depends(require_current_user)) -> list[dict[str, Any]]:
    return db.list_rag_sessions(owner_id=user["id"])


@router.post("/rag/sessions", response_model=RagSessionOut)
def create_rag_session(
    body: RagSessionCreate,
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    sid = str(uuid.uuid4())
    return db.create_rag_session(
        session_id=sid,
        title=body.title or "新对话",
        scope_mode=body.scope_mode,
        document_ids=body.document_ids,
        owner_id=user["id"],
    )


@router.patch("/rag/sessions/{session_id}", response_model=RagSessionOut)
def rename_rag_session(
    session_id: str,
    body: RagSessionUpdate,
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    updated = db.rename_rag_session(session_id, body.title, owner_id=user["id"])
    if not updated:
        raise HTTPException(status_code=404, detail="对话不存在")
    return updated


@router.delete("/rag/sessions/{session_id}")
def delete_rag_session(session_id: str, user: dict[str, Any] = Depends(require_current_user)) -> dict[str, bool]:
    deleted = db.delete_rag_session(session_id, owner_id=user["id"])
    if not deleted:
        raise HTTPException(status_code=404, detail="对话不存在")
    return {"deleted": True}


@router.post("/rag/attachments")
async def upload_rag_attachments(
    files: list[UploadFile] = File(...),
    user: dict[str, Any] = Depends(require_current_user),
) -> list[dict[str, Any]]:
    if not files:
        raise HTTPException(status_code=400, detail="请选择要上传的图片或文档")
    att_root = (settings.upload_dir / "_rag_attachments").resolve()
    att_root.mkdir(parents=True, exist_ok=True)
    max_bytes = min(40, settings.max_upload_mb) * 1024 * 1024
    results: list[dict[str, Any]] = []
    for f in files[:8]:
        orig_name = Path(f.filename or "attachment").name
        att_id = str(uuid.uuid4())
        att_dir = (att_root / att_id).resolve()
        att_dir.mkdir(parents=True, exist_ok=True)
        dest = (att_dir / orig_name).resolve()
        if not dest.is_relative_to(att_dir):
            raise HTTPException(status_code=400, detail="非法文件名")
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
        db.register_rag_attachment(att_id, user["id"], orig_name, str(dest))
        meta = ai_service.process_rag_attachment(att_id, orig_name, dest, f.content_type or "")
        results.append(meta)
    return results


@router.get("/rag/attachments/{att_id}/file")
def get_rag_attachment_file(
    att_id: str,
    user: dict[str, Any] = Depends(require_current_user),
) -> FileResponse:
    rec = db.get_rag_attachment(att_id, owner_id=user["id"])
    if not rec:
        raise HTTPException(status_code=404, detail="附件不存在或无权访问")
    att_root = (settings.upload_dir / "_rag_attachments").resolve()
    path = Path(rec["file_path"]).resolve()
    if not path.is_relative_to(att_root) or not path.exists():
        raise HTTPException(status_code=404, detail="附件文件缺失")
    return FileResponse(str(path))


@router.get("/rag/history", response_model=list[GlobalRagMessageOut])
def get_rag_history(
    session_id: str | None = Query(default=None),
    user: dict[str, Any] = Depends(require_current_user),
) -> list[dict[str, Any]]:
    return db.list_rag_messages(session_id=session_id or None, owner_id=user["id"])


@router.delete("/rag/history")
def clear_rag_history(
    session_id: str | None = Query(default=None),
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, bool]:
    db.clear_rag_messages(session_id=session_id or None, owner_id=user["id"])
    return {"cleared": True}


@router.post("/rag/chat/stream")
def stream_rag_chat(
    body: GlobalRagRequest,
    user: dict[str, Any] = Depends(require_current_user),
) -> StreamingResponse:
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
            owner_id=user["id"],
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/documents/{doc_id}/geo-map")
def get_document_geo_map(
    doc_id: str,
    force: bool = Query(False),
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    try:
        geo_map = ai_service.get_or_extract_document_geo_map(doc_id, force=force, owner_id=user["id"])
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"document_id": doc_id, "geo_map": geo_map}


@router.post("/documents/{doc_id}/geo-map")
def refresh_document_geo_map(
    doc_id: str,
    force: bool = Query(True),
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    try:
        geo_map = ai_service.get_or_extract_document_geo_map(doc_id, force=force, owner_id=user["id"])
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"document_id": doc_id, "geo_map": geo_map}


@router.get("/library/geo-atlas")
def get_library_geo_atlas(
    force: bool = Query(False),
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    atlas = ai_service.get_or_build_library_geo_atlas(owner_id=user["id"], force=force)
    return {"geo_map": atlas}


@router.post("/library/geo-atlas")
def rebuild_library_geo_atlas(
    force: bool = Query(True),
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    atlas = ai_service.get_or_build_library_geo_atlas(owner_id=user["id"], force=force)
    return {"geo_map": atlas}


# --- Ontology, Incremental Global Knowledge Graph & Per-Document Subgraph ---
@router.get("/library/ontology")
def get_library_ontology(
    force_expand: bool = Query(False),
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    ont = kg_service.get_or_build_ontology(owner_id=user["id"], force_llm_expand=force_expand)
    return {"ontology": ont}


@router.post("/library/ontology/expand")
def expand_library_ontology(
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    ont = kg_service.get_or_build_ontology(owner_id=user["id"], force_llm_expand=True)
    return {"ontology": ont}


@router.put("/library/ontology")
def update_library_ontology(
    body: OntologyPayload,
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    ont = kg_service.save_manual_ontology(owner_id=user["id"], payload=body.model_dump())
    return {"ontology": ont}


@router.get("/library/kg")
def get_library_knowledge_graph(
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    kg = kg_service.get_library_kg(owner_id=user["id"])
    return {"knowledge_graph": kg}


@router.post("/library/kg/sync")
def sync_library_knowledge_graph(
    body: LibraryKgSyncRequest | None = None,
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    req = body or LibraryKgSyncRequest()
    kg = kg_service.sync_library_kg(
        owner_id=user["id"],
        mode=req.mode,
        evolve_ontology=req.evolve_ontology,
        max_docs=req.max_docs,
    )
    ont = kg_service.get_or_build_ontology(owner_id=user["id"], force_llm_expand=False)
    return {"knowledge_graph": kg, "ontology": ont}


@router.post("/library/kg/sync/stream")
def stream_sync_library_knowledge_graph(
    body: LibraryKgSyncRequest | None = None,
    user: dict[str, Any] = Depends(require_current_user),
) -> StreamingResponse:
    req = body or LibraryKgSyncRequest()
    owner_id = user["id"]
    q: queue.Queue[dict[str, Any]] = queue.Queue()

    def _worker() -> None:
        try:
            kg = kg_service.sync_library_kg(
                owner_id=owner_id,
                mode=req.mode,
                evolve_ontology=req.evolve_ontology,
                max_docs=req.max_docs,
                progress_cb=lambda prog: q.put({"type": "progress", **prog}),
            )
            ont = kg_service.get_or_build_ontology(owner_id=owner_id, force_llm_expand=False)
            q.put({"type": "done", "knowledge_graph": kg, "ontology": ont})
        except Exception as exc:
            q.put({"type": "error", "message": str(exc)})

    threading.Thread(target=_worker, daemon=True).start()

    def _gen():
        while True:
            try:
                ev = q.get(timeout=20)
            except queue.Empty:
                yield ": keepalive\n\n"
                continue
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
            if ev.get("type") in ("done", "error"):
                break

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/documents/{doc_id}/kg")
def get_document_knowledge_graph(
    doc_id: str,
    force: bool = Query(False),
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    try:
        kg = kg_service.extract_document_kg(doc_id, owner_id=user["id"], force=force, evolve_ontology=False)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"document_id": doc_id, "knowledge_graph": kg}


# --- Liaozhai Global Dissemination Story Map Dataset ---
@router.get("/library/liaozhai-map")
def get_liaozhai_diffusion_map(
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    return {"dataset": liaozhai_service.get_owner_liaozhai_dataset(user["id"])}


@router.post("/library/liaozhai-map/upload")
async def upload_liaozhai_diffusion_map(
    file: UploadFile = File(...),
    mode: str = Form("replace"),
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    filename = (file.filename or "dataset.xlsx").strip()
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传文件为空")
    try:
        dataset = liaozhai_service.upload_owner_liaozhai_dataset(
            owner_id=user["id"],
            filename=filename,
            content=content,
            mode=mode,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"dataset": dataset}


@router.post("/library/liaozhai-map/reset")
def reset_liaozhai_diffusion_map(
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    return {"dataset": liaozhai_service.reset_owner_liaozhai_dataset(user["id"])}


@router.post("/documents/{doc_id}/kg")
def rebuild_document_knowledge_graph(
    doc_id: str,
    force: bool = Query(True),
    evolve_ontology: bool = Query(True),
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    try:
        kg = kg_service.extract_document_kg(
            doc_id,
            owner_id=user["id"],
            force=force,
            evolve_ontology=evolve_ontology,
        )
        # Re-assemble cached global KG cleanly without incurring extra LLM cost
        kg_service.sync_library_kg(owner_id=user["id"], mode="incremental", evolve_ontology=False, max_docs=0)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"document_id": doc_id, "knowledge_graph": kg}


# --- Liaozhai Global Dissemination Story Map Dataset ---
@router.get("/library/liaozhai-map")
def get_liaozhai_diffusion_map(
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    return {"dataset": liaozhai_service.get_owner_liaozhai_dataset(user["id"])}


@router.post("/library/liaozhai-map/upload")
async def upload_liaozhai_diffusion_map(
    file: UploadFile = File(...),
    mode: str = Form("replace"),
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    filename = (file.filename or "dataset.xlsx").strip()
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传文件为空")
    try:
        dataset = liaozhai_service.upload_owner_liaozhai_dataset(
            owner_id=user["id"],
            filename=filename,
            content=content,
            mode=mode,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"dataset": dataset}


@router.post("/library/liaozhai-map/reset")
def reset_liaozhai_diffusion_map(
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    return {"dataset": liaozhai_service.reset_owner_liaozhai_dataset(user["id"])}
