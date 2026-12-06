from __future__ import annotations

import hashlib
import shutil
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from app.core.auth import require_current_user
from app.core.config import settings
from app.core.database import db, utc_now
from app.models.schemas import (
    BatchOut,
    BlockOut,
    ChatMessageOut,
    ChatRequest,
    DocumentDetail,
    DocumentSearchHit,
    DocumentSummary,
    SearchHit,
    SummaryOut,
    SummaryRequest,
    UpdateBlockRequest,
    UpdateDocumentMetaRequest,
)
from app.services.ai_service import ai_service
from app.services.document_loader import SUPPORTED_EXTS
from app.services.task_manager import task_manager

router = APIRouter(prefix="/documents", tags=["documents"])


def _safe_filename(name: str) -> str:
    clean = Path(name or "document").name
    return clean.replace("/", "_").replace("\\", "_")


def _safe_disk_filename(orig_name: str, file_sha256: str = "") -> str:
    """Keep disk filenames safely under Linux NAME_MAX (255 bytes) even for long CJK names."""
    p = Path(orig_name or "document")
    ext = p.suffix.lower()[:16]
    raw_stem = (p.stem or "doc").encode("utf-8")
    if len(raw_stem) <= 80:
        safe_stem = p.stem or "doc"
    else:
        clipped = raw_stem[:80].decode("utf-8", errors="ignore").rstrip(" _-.")
        suffix = (file_sha256[:8] if file_sha256 else uuid.uuid4().hex[:8])
        safe_stem = f"{clipped or 'doc'}_{suffix}"
    return f"{safe_stem}{ext}"


@router.post("/upload", response_model=BatchOut)
async def upload_documents(
    files: list[UploadFile] = File(...),
    preprocess_mode: str = Form("auto"),
    category: str = Form("默认文档集"),
    country: str = Form(""),
    batch_name: str = Form(""),
    skip_unsupported: bool = Form(True),
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    owner_id = user["id"]
    if not files:
        raise HTTPException(status_code=400, detail="请至少选择一个文档文件")

    if preprocess_mode not in {"auto", "photo", "scan", "electronic", "none"}:
        preprocess_mode = "auto"

    settings.ensure_dirs()
    tmp_dir = settings.upload_dir / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    batch_id = str(uuid.uuid4())
    effective_category = category.strip() or "默认文档集"

    created_docs: list[dict[str, Any]] = []
    reused_docs: list[dict[str, Any]] = []
    staged_docs: list[dict[str, Any]] = []
    skipped_existing_docs = 0
    resumed_docs = 0
    seen_hashes_in_req: set[str] = set()
    max_bytes = settings.max_upload_mb * 1024 * 1024

    for up in files:
        raw_rel = (up.filename or "untitled").replace("\\", "/")
        orig_name = _safe_filename(raw_rel)
        ext = Path(orig_name).suffix.lower()
        if orig_name.startswith((".", "~$")) or ext not in SUPPORTED_EXTS:
            if skip_unsupported:
                continue
            raise HTTPException(status_code=400, detail=f"不支持的文件格式: {orig_name}")

        tmp_path = tmp_dir / f"{uuid.uuid4().hex}{ext}"
        hasher = hashlib.sha256()
        size = 0
        try:
            with tmp_path.open("wb") as f:
                while True:
                    chunk = await up.read(1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > max_bytes:
                        raise HTTPException(status_code=413, detail=f"文件超过大小上限 ({settings.max_upload_mb}MB): {orig_name}")
                    hasher.update(chunk)
                    f.write(chunk)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

        file_sha256 = hasher.hexdigest()
        if file_sha256 in seen_hashes_in_req:
            tmp_path.unlink(missing_ok=True)
            skipped_existing_docs += 1
            continue
        seen_hashes_in_req.add(file_sha256)

        existing = db.find_existing_document(file_sha256, orig_name, size, owner_id=owner_id)
        if existing:
            tmp_path.unlink(missing_ok=True)
            if not existing.get("file_sha256"):
                db.update_document(existing["id"], file_sha256=file_sha256)
            if existing.get("status") == "completed":
                skipped_existing_docs += 1
                reused_docs.append(existing)
            elif existing.get("status") in ("paused", "failed"):
                resumed = task_manager.resume_document(existing["id"], force_reocr=False)
                resumed_docs += 1
                reused_docs.append(resumed or existing)
            else:
                skipped_existing_docs += 1
                reused_docs.append(existing)
            continue

        doc_id = str(uuid.uuid4())
        doc_upload_dir = settings.upload_dir / doc_id
        doc_upload_dir.mkdir(parents=True, exist_ok=True)
        disk_name = _safe_disk_filename(orig_name, file_sha256)
        dest_path = doc_upload_dir / disk_name
        shutil.move(str(tmp_path), str(dest_path))

        rel_parent = str(Path(raw_rel).parent).replace("\\", "/")
        folder_note = f"目录路径：{rel_parent}" if rel_parent and rel_parent != "." else ""
        staged_docs.append(
            {
                "doc_id": doc_id,
                "filename": orig_name,
                "file_ext": ext,
                "file_size": size,
                "file_sha256": file_sha256,
                "source_path": str(dest_path),
                "notes": folder_note,
            }
        )

    if not staged_docs and not reused_docs:
        raise HTTPException(status_code=400, detail="未检测到可解析的文档文件（支持 PDF / Word / 图片）")

    if not staged_docs:
        now = utc_now()
        return {
            "id": batch_id,
            "name": batch_name.strip() or f"{effective_category} · 跳过已识别 {skipped_existing_docs} 份",
            "preprocess_mode": preprocess_mode,
            "status": "completed",
            "total_docs": len(reused_docs),
            "completed_docs": sum(1 for d in reused_docs if d.get("status") == "completed"),
            "failed_docs": sum(1 for d in reused_docs if d.get("status") == "failed"),
            "progress": 100.0,
            "created_at": now,
            "updated_at": now,
            "documents": reused_docs,
            "created_docs": 0,
            "skipped_existing_docs": skipped_existing_docs,
            "resumed_docs": resumed_docs,
        }

    effective_batch_name = batch_name.strip() or f"{effective_category} · {len(staged_docs)} 份文档"
    db.create_batch(batch_id, effective_batch_name, preprocess_mode, len(staged_docs), owner_id=owner_id)

    for item in staged_docs:
        doc = db.create_document(
            doc_id=item["doc_id"],
            batch_id=batch_id,
            filename=item["filename"],
            file_ext=item["file_ext"],
            file_size=item["file_size"],
            file_sha256=item["file_sha256"],
            source_path=item["source_path"],
            category=effective_category,
            preprocess_mode=preprocess_mode,
            country=country.strip(),
            notes=item["notes"],
            owner_id=owner_id,
        )
        created_docs.append(doc)

    for doc in created_docs:
        task_manager.submit_document(doc["id"])

    batch = db.get_batch(batch_id, owner_id=owner_id)
    assert batch is not None
    batch["documents"] = created_docs + reused_docs
    batch["created_docs"] = len(created_docs)
    batch["skipped_existing_docs"] = skipped_existing_docs
    batch["resumed_docs"] = resumed_docs
    return batch


@router.post("/tasks/pause-all")
def pause_all_tasks(user: dict[str, Any] = Depends(require_current_user)) -> dict[str, int]:
    return task_manager.pause_all_tasks(owner_id=user["id"])


@router.post("/tasks/resume-all")
def resume_all_tasks(user: dict[str, Any] = Depends(require_current_user)) -> dict[str, int]:
    return task_manager.resume_all_tasks(owner_id=user["id"])


@router.post("/deduplicate")
def deduplicate_documents(user: dict[str, Any] = Depends(require_current_user)) -> dict[str, int]:
    return db.deduplicate_queued_documents(owner_id=user["id"])


@router.get("", response_model=list[DocumentSummary])
def list_documents(
    batch_id: str | None = Query(None),
    status: str | None = Query(None),
    language: str | None = Query(None),
    country: str | None = Query(None),
    category: str | None = Query(None),
    query: str | None = Query(None),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    user: dict[str, Any] = Depends(require_current_user),
) -> list[dict[str, Any]]:
    return db.list_documents(
        batch_id=batch_id,
        status=status,
        language=language,
        country=country,
        category=category,
        query=query,
        date_from=date_from,
        date_to=date_to,
        owner_id=user["id"],
    )


@router.get("/search", response_model=list[SearchHit])
def search_library(
    q: str = Query(..., min_length=1),
    language: str | None = Query(None),
    country: str | None = Query(None),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    user: dict[str, Any] = Depends(require_current_user),
) -> list[dict[str, Any]]:
    return db.search_library(
        query=q,
        language=language,
        country=country,
        date_from=date_from,
        date_to=date_to,
        owner_id=user["id"],
    )


@router.get("/events")
async def stream_all_events(
    batch_id: str | None = Query(None),
    user: dict[str, Any] = Depends(require_current_user),
) -> StreamingResponse:
    return StreamingResponse(
        task_manager.events.stream(batch_id=batch_id, owner_id=user["id"]),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{doc_id}", response_model=DocumentDetail)
def get_document_detail(doc_id: str, user: dict[str, Any] = Depends(require_current_user)) -> dict[str, Any]:
    doc = db.get_document(doc_id, owner_id=user["id"])
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    pages = db.get_document_pages_with_blocks(doc_id)
    for p in pages:
        idx = p["page_index"]
        p["original_image_url"] = f"{settings.api_prefix}/documents/{doc_id}/pages/{idx}/image?kind=original"
        p["preprocessed_image_url"] = f"{settings.api_prefix}/documents/{doc_id}/pages/{idx}/image?kind=preprocessed"
        for b in p.get("blocks", []):
            if b.get("image_path"):
                b["image_url"] = f"{settings.api_prefix}/documents/{doc_id}/blocks/{b['id']}/image"
    doc["pages"] = pages
    return doc


@router.get("/{doc_id}/search", response_model=list[DocumentSearchHit])
def search_single_document(
    doc_id: str,
    q: str = Query(..., min_length=1),
    user: dict[str, Any] = Depends(require_current_user),
) -> list[dict[str, Any]]:
    doc = db.get_document(doc_id, owner_id=user["id"])
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    return db.search_document(doc_id, q)


@router.get("/{doc_id}/pages/{page_index}/image")
def get_page_image(
    doc_id: str,
    page_index: int,
    kind: str = Query("original", pattern="^(original|preprocessed)$"),
    user: dict[str, Any] = Depends(require_current_user),
) -> FileResponse:
    if not db.get_document(doc_id, owner_id=user["id"]):
        raise HTTPException(status_code=404, detail="文档不存在")
    page = db.get_page(doc_id, page_index)
    if not page:
        raise HTTPException(status_code=404, detail="页面不存在")
    path_str = page["original_image_path"] if kind == "original" else page["preprocessed_image_path"]
    path = Path(path_str).resolve()
    if not path.is_relative_to(settings.work_dir.resolve()) or not path.exists():
        raise HTTPException(status_code=404, detail="页面图像文件缺失")
    return FileResponse(str(path), media_type="image/png")


@router.get("/{doc_id}/thumbnail")
def get_document_thumbnail(doc_id: str, user: dict[str, Any] = Depends(require_current_user)) -> FileResponse:
    src_str = db.get_document_thumbnail_source(doc_id, owner_id=user["id"])
    if not src_str:
        raise HTTPException(status_code=404, detail="暂无缩略图")
    src = Path(src_str).resolve()
    if not (src.is_relative_to(settings.work_dir.resolve()) or src.is_relative_to(settings.upload_dir.resolve())) or not src.exists():
        raise HTTPException(status_code=404, detail="缩略图源文件缺失")

    thumb_dir = settings.work_dir / doc_id
    thumb_dir.mkdir(parents=True, exist_ok=True)
    # Invalidate cached thumb if source path mtime differs (e.g. after reprocess)
    thumb_path = thumb_dir / f"thumb_{src.stem}.jpg"
    if not thumb_path.exists() or thumb_path.stat().st_mtime < src.stat().st_mtime:
        try:
            from PIL import Image

            with Image.open(src) as im:
                rgb = im.convert("RGB")
                rgb.thumbnail((560, 420))
                rgb.save(thumb_path, format="JPEG", quality=86)
        except Exception:
            return FileResponse(str(src))
    return FileResponse(str(thumb_path), media_type="image/jpeg")


@router.get("/{doc_id}/blocks/{block_id}/image")
def get_block_image(
    doc_id: str,
    block_id: str,
    user: dict[str, Any] = Depends(require_current_user),
) -> FileResponse:
    if not db.get_document(doc_id, owner_id=user["id"]):
        raise HTTPException(status_code=404, detail="文档不存在")
    blk = db.get_block(doc_id, block_id)
    if not blk or not blk.get("image_path"):
        raise HTTPException(status_code=404, detail="图像区域不存在")
    path = Path(blk["image_path"]).resolve()
    if not path.is_relative_to(settings.work_dir.resolve()) or not path.exists():
        raise HTTPException(status_code=404, detail="图像文件缺失")
    return FileResponse(str(path), media_type="image/png")


@router.patch("/{doc_id}/blocks/{block_id}", response_model=BlockOut)
def update_block(
    doc_id: str,
    block_id: str,
    body: UpdateBlockRequest,
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    doc = db.get_document(doc_id, owner_id=user["id"])
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    updated = db.update_block_content(
        block_id,
        edited_content=body.edited_content,
        translated_content=body.translated_content,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="文本块不存在")
    if updated.get("image_path"):
        updated["image_url"] = f"{settings.api_prefix}/documents/{doc_id}/blocks/{block_id}/image"
    return updated


@router.patch("/{doc_id}/meta", response_model=DocumentSummary)
def update_document_meta(
    doc_id: str,
    body: UpdateDocumentMetaRequest,
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    if not db.get_document(doc_id, owner_id=user["id"]):
        raise HTTPException(status_code=404, detail="文档不存在")
    updates: dict[str, Any] = {}
    if body.filename is not None and body.filename.strip():
        updates["filename"] = _safe_filename(body.filename)
    if body.category is not None:
        updates["category"] = body.category.strip() or "默认文档集"
    if body.country is not None:
        updates["country"] = body.country.strip()
    if body.notes is not None:
        updates["notes"] = body.notes.strip()
    if body.preprocess_mode is not None:
        updates["preprocess_mode"] = body.preprocess_mode
    doc = db.update_document(doc_id, **updates)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    return doc


@router.post("/{doc_id}/pause", response_model=DocumentSummary)
def pause_document_endpoint(doc_id: str, user: dict[str, Any] = Depends(require_current_user)) -> dict[str, Any]:
    if not db.get_document(doc_id, owner_id=user["id"]):
        raise HTTPException(status_code=404, detail="文档不存在")
    doc = task_manager.pause_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    return doc


@router.post("/{doc_id}/resume", response_model=DocumentSummary)
def resume_document_endpoint(
    doc_id: str,
    force_reocr: bool = Query(False),
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    if not db.get_document(doc_id, owner_id=user["id"]):
        raise HTTPException(status_code=404, detail="文档不存在")
    doc = task_manager.resume_document(doc_id, force_reocr=force_reocr)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    return doc


@router.post("/{doc_id}/reprocess", response_model=DocumentSummary)
def reprocess_document(
    doc_id: str,
    preprocess_mode: str | None = Query(None),
    force: bool = Query(True),
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    doc = db.get_document(doc_id, owner_id=user["id"])
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    updates: dict[str, Any] = {
        "status": "queued",
        "stage": "重新排队中",
        "error_message": "",
    }
    if force:
        updates.update(
            {
                "progress": 0.0,
                "processed_pages": 0,
                "translation_status": "none",
                "translated_pages": 0,
                "translation_progress": 0.0,
            }
        )
    if preprocess_mode in {"auto", "photo", "scan", "electronic", "none"}:
        updates["preprocess_mode"] = preprocess_mode
    doc = db.update_document(doc_id, **updates)
    assert doc is not None
    task_manager.submit_document(doc_id, force_reocr=force)
    return doc


@router.post("/{doc_id}/translate", response_model=DocumentSummary)
def translate_document_endpoint(
    doc_id: str,
    force: bool = Query(False),
    async_mode: bool = Query(False),
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    doc = db.get_document(doc_id, owner_id=user["id"])
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    try:
        if async_mode:
            updated = db.update_document(
                doc_id,
                translation_status="translating",
                translated_pages=0,
                translation_progress=0.0,
            )
            assert updated is not None
            task_manager.submit_translation(doc_id, force=force)
            return updated
        updated = ai_service.translate_document(
            doc_id,
            force=force,
            progress_cb=lambda *_a: task_manager._emit_doc_update(doc_id, event_type="doc_page_translated"),
        )
        task_manager._emit_doc_update(doc_id, event_type="doc_translated")
        return updated
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"翻译失败: {exc}")


@router.get("/{doc_id}/summaries", response_model=list[SummaryOut])
def get_summaries(
    doc_id: str,
    scope: str | None = Query(None),
    user: dict[str, Any] = Depends(require_current_user),
) -> list[dict[str, Any]]:
    doc = db.get_document(doc_id, owner_id=user["id"])
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    return db.list_summaries(doc_id, scope)


@router.post("/{doc_id}/summaries", response_model=list[SummaryOut])
def create_summaries(
    doc_id: str,
    body: SummaryRequest,
    user: dict[str, Any] = Depends(require_current_user),
) -> list[dict[str, Any]]:
    doc = db.get_document(doc_id, owner_id=user["id"])
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    try:
        return ai_service.generate_summaries(doc_id, scope=body.scope, force=body.force)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"生成总结失败: {exc}")


@router.get("/{doc_id}/chat", response_model=list[ChatMessageOut])
def get_chat_history(doc_id: str, user: dict[str, Any] = Depends(require_current_user)) -> list[dict[str, Any]]:
    doc = db.get_document(doc_id, owner_id=user["id"])
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    return db.list_chat_messages(doc_id)


@router.post("/{doc_id}/chat", response_model=ChatMessageOut)
def send_chat_message(
    doc_id: str,
    body: ChatRequest,
    user: dict[str, Any] = Depends(require_current_user),
) -> dict[str, Any]:
    doc = db.get_document(doc_id, owner_id=user["id"])
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    try:
        return ai_service.chat_with_document(doc_id, body.question)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"智能问答失败: {exc}")


@router.post("/{doc_id}/chat/stream")
def stream_chat_message(
    doc_id: str,
    body: ChatRequest,
    user: dict[str, Any] = Depends(require_current_user),
) -> StreamingResponse:
    doc = db.get_document(doc_id, owner_id=user["id"])
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    if not body.question.strip():
        raise HTTPException(status_code=400, detail="请输入问题")
    return StreamingResponse(
        ai_service.stream_chat_with_document(doc_id, body.question),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.delete("/{doc_id}/chat")
def clear_chat(doc_id: str, user: dict[str, Any] = Depends(require_current_user)) -> dict[str, str]:
    if not db.get_document(doc_id, owner_id=user["id"]):
        raise HTTPException(status_code=404, detail="文档不存在")
    db.clear_chat_messages(doc_id)
    return {"cleared": doc_id}


@router.delete("/{doc_id}")
def delete_document(doc_id: str, user: dict[str, Any] = Depends(require_current_user)) -> dict[str, str]:
    doc = db.delete_document(doc_id, owner_id=user["id"])
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    shutil.rmtree(settings.upload_dir / doc_id, ignore_errors=True)
    shutil.rmtree(settings.work_dir / doc_id, ignore_errors=True)
    return {"deleted": doc_id}
