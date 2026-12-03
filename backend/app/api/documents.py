from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from app.core.config import settings
from app.core.database import db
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


@router.post("/upload", response_model=BatchOut)
async def upload_documents(
    files: list[UploadFile] = File(...),
    preprocess_mode: str = Form("auto"),
    category: str = Form("默认文档集"),
    country: str = Form(""),
    batch_name: str = Form(""),
    skip_unsupported: bool = Form(True),
) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="请至少选择一个文档文件")

    if preprocess_mode not in {"auto", "photo", "scan", "electronic", "none"}:
        preprocess_mode = "auto"

    settings.ensure_dirs()
    batch_id = str(uuid.uuid4())
    effective_category = category.strip() or "默认文档集"

    created_docs: list[dict[str, Any]] = []
    staged_docs: list[dict[str, Any]] = []
    max_bytes = settings.max_upload_mb * 1024 * 1024

    for up in files:
        raw_rel = (up.filename or "untitled").replace("\\", "/")
        orig_name = _safe_filename(raw_rel)
        ext = Path(orig_name).suffix.lower()
        if orig_name.startswith((".", "~$")) or ext not in SUPPORTED_EXTS:
            if skip_unsupported:
                continue
            raise HTTPException(status_code=400, detail=f"不支持的文件格式: {orig_name}")

        doc_id = str(uuid.uuid4())
        doc_upload_dir = settings.upload_dir / doc_id
        doc_upload_dir.mkdir(parents=True, exist_ok=True)
        dest_path = doc_upload_dir / orig_name

        size = 0
        with dest_path.open("wb") as f:
            while True:
                chunk = await up.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    dest_path.unlink(missing_ok=True)
                    raise HTTPException(status_code=413, detail=f"文件超过大小上限 ({settings.max_upload_mb}MB): {orig_name}")
                f.write(chunk)

        rel_parent = str(Path(raw_rel).parent).replace("\\", "/")
        folder_note = f"目录路径：{rel_parent}" if rel_parent and rel_parent != "." else ""
        staged_docs.append(
            {
                "doc_id": doc_id,
                "filename": orig_name,
                "file_ext": ext,
                "file_size": size,
                "source_path": str(dest_path),
                "notes": folder_note,
            }
        )

    if not staged_docs:
        raise HTTPException(status_code=400, detail="未检测到可解析的文档文件（支持 PDF / Word / 图片）")

    effective_batch_name = batch_name.strip() or f"{effective_category} · {len(staged_docs)} 份文档"
    db.create_batch(batch_id, effective_batch_name, preprocess_mode, len(staged_docs))

    for item in staged_docs:
        doc = db.create_document(
            doc_id=item["doc_id"],
            batch_id=batch_id,
            filename=item["filename"],
            file_ext=item["file_ext"],
            file_size=item["file_size"],
            source_path=item["source_path"],
            category=effective_category,
            preprocess_mode=preprocess_mode,
            country=country.strip(),
            notes=item["notes"],
        )
        created_docs.append(doc)

    for doc in created_docs:
        task_manager.submit_document(doc["id"])

    batch = db.get_batch(batch_id)
    assert batch is not None
    batch["documents"] = created_docs
    return batch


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
    )


@router.get("/search", response_model=list[SearchHit])
def search_library(
    q: str = Query(..., min_length=1),
    language: str | None = Query(None),
    country: str | None = Query(None),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
) -> list[dict[str, Any]]:
    return db.search_library(
        query=q,
        language=language,
        country=country,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/events")
async def stream_all_events(batch_id: str | None = Query(None)) -> StreamingResponse:
    return StreamingResponse(
        task_manager.events.stream(batch_id=batch_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{doc_id}", response_model=DocumentDetail)
def get_document_detail(doc_id: str) -> dict[str, Any]:
    doc = db.get_document(doc_id)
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
def search_single_document(doc_id: str, q: str = Query(..., min_length=1)) -> list[dict[str, Any]]:
    doc = db.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    return db.search_document(doc_id, q)


@router.get("/{doc_id}/pages/{page_index}/image")
def get_page_image(
    doc_id: str,
    page_index: int,
    kind: str = Query("original", pattern="^(original|preprocessed)$"),
) -> FileResponse:
    page = db.get_page(doc_id, page_index)
    if not page:
        raise HTTPException(status_code=404, detail="页面不存在")
    path_str = page["original_image_path"] if kind == "original" else page["preprocessed_image_path"]
    path = Path(path_str)
    if not path.exists():
        raise HTTPException(status_code=404, detail="页面图像文件缺失")
    return FileResponse(str(path), media_type="image/png")


@router.get("/{doc_id}/thumbnail")
def get_document_thumbnail(doc_id: str) -> FileResponse:
    src_str = db.get_document_thumbnail_source(doc_id)
    if not src_str:
        raise HTTPException(status_code=404, detail="暂无缩略图")
    src = Path(src_str)
    if not src.exists():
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
def get_block_image(doc_id: str, block_id: str) -> FileResponse:
    blk = db.get_block(doc_id, block_id)
    if not blk or not blk.get("image_path"):
        raise HTTPException(status_code=404, detail="图像区域不存在")
    path = Path(blk["image_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="图像文件缺失")
    return FileResponse(str(path), media_type="image/png")


@router.patch("/{doc_id}/blocks/{block_id}", response_model=BlockOut)
def update_block(doc_id: str, block_id: str, body: UpdateBlockRequest) -> dict[str, Any]:
    doc = db.get_document(doc_id)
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
def update_document_meta(doc_id: str, body: UpdateDocumentMetaRequest) -> dict[str, Any]:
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


@router.post("/{doc_id}/reprocess", response_model=DocumentSummary)
def reprocess_document(
    doc_id: str,
    preprocess_mode: str | None = Query(None),
) -> dict[str, Any]:
    doc = db.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    updates: dict[str, Any] = {
        "status": "queued",
        "stage": "重新排队中",
        "progress": 0.0,
        "processed_pages": 0,
        "translation_status": "none",
        "translated_pages": 0,
        "translation_progress": 0.0,
        "error_message": "",
    }
    if preprocess_mode in {"auto", "photo", "scan", "electronic", "none"}:
        updates["preprocess_mode"] = preprocess_mode
    doc = db.update_document(doc_id, **updates)
    assert doc is not None
    task_manager.submit_document(doc_id)
    return doc


@router.post("/{doc_id}/translate", response_model=DocumentSummary)
def translate_document_endpoint(
    doc_id: str,
    force: bool = Query(False),
    async_mode: bool = Query(False),
) -> dict[str, Any]:
    doc = db.get_document(doc_id)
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
def get_summaries(doc_id: str, scope: str | None = Query(None)) -> list[dict[str, Any]]:
    doc = db.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    return db.list_summaries(doc_id, scope)


@router.post("/{doc_id}/summaries", response_model=list[SummaryOut])
def create_summaries(doc_id: str, body: SummaryRequest) -> list[dict[str, Any]]:
    doc = db.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    try:
        return ai_service.generate_summaries(doc_id, scope=body.scope, force=body.force)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"生成总结失败: {exc}")


@router.get("/{doc_id}/chat", response_model=list[ChatMessageOut])
def get_chat_history(doc_id: str) -> list[dict[str, Any]]:
    doc = db.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    return db.list_chat_messages(doc_id)


@router.post("/{doc_id}/chat", response_model=ChatMessageOut)
def send_chat_message(doc_id: str, body: ChatRequest) -> dict[str, Any]:
    doc = db.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    try:
        return ai_service.chat_with_document(doc_id, body.question)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"智能问答失败: {exc}")


@router.post("/{doc_id}/chat/stream")
def stream_chat_message(doc_id: str, body: ChatRequest) -> StreamingResponse:
    doc = db.get_document(doc_id)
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
def clear_chat(doc_id: str) -> dict[str, str]:
    db.clear_chat_messages(doc_id)
    return {"cleared": doc_id}


@router.delete("/{doc_id}")
def delete_document(doc_id: str) -> dict[str, str]:
    doc = db.delete_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    shutil.rmtree(settings.upload_dir / doc_id, ignore_errors=True)
    shutil.rmtree(settings.work_dir / doc_id, ignore_errors=True)
    return {"deleted": doc_id}
