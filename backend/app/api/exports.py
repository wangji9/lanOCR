from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from app.core.auth import require_current_user
from app.core.database import db
from app.models.schemas import BatchExportRequest, ExportFormat, ExportLayout
from app.services.exporter import export_batch_zip, export_document

router = APIRouter(prefix="/exports", tags=["exports"])


def _content_disposition(filename: str) -> str:
    quoted = quote(filename)
    return f"attachment; filename=\"export\"; filename*=UTF-8''{quoted}"


@router.get("/document/{doc_id}")
def download_document_export(
    doc_id: str,
    format: ExportFormat = Query("docx"),
    layout: ExportLayout = Query("reading"),
    sections: str = Query("ocr"),
    include_language_tags: bool = Query(False),
    include_original_images: bool = Query(False),
    user: dict[str, Any] = Depends(require_current_user),
) -> Response:
    if not db.get_document(doc_id, owner_id=user["id"]):
        raise HTTPException(status_code=404, detail="文档不存在或无访问权限")
    sec_list = [s.strip() for s in sections.split(",") if s.strip()] or ["ocr"]
    try:
        data, filename, mime = export_document(
            doc_id=doc_id,
            fmt=format,
            layout=layout,
            sections=sec_list,
            include_language_tags=include_language_tags,
            include_original_images=include_original_images,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"导出失败: {exc}")

    return Response(
        content=data,
        media_type=mime,
        headers={"Content-Disposition": _content_disposition(filename)},
    )


@router.post("/batch")
def download_batch_export(
    req: BatchExportRequest,
    user: dict[str, Any] = Depends(require_current_user),
) -> Response:
    if not req.document_ids:
        raise HTTPException(status_code=400, detail="请先选择需要导出的文档")
    owned_ids = [did for did in req.document_ids if db.get_document(did, owner_id=user["id"])]
    if not owned_ids:
        raise HTTPException(status_code=404, detail="所选文档不存在或无权限导出")
    data, filename = export_batch_zip(
        document_ids=owned_ids,
        fmt=req.format,
        layout=req.layout,
        sections=list(req.sections),
        include_language_tags=req.include_language_tags,
        include_original_images=req.include_original_images,
    )
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": _content_disposition(filename)},
    )
