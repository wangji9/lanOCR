from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.core.database import db
from app.models.schemas import BatchOut
from app.services.task_manager import task_manager

router = APIRouter(prefix="/batches", tags=["batches"])


@router.get("", response_model=list[BatchOut])
def list_batches() -> list[dict[str, Any]]:
    batches = db.list_batches(limit=40)
    for b in batches:
        b["documents"] = db.list_documents(batch_id=b["id"])
    return batches


@router.get("/{batch_id}", response_model=BatchOut)
def get_batch(batch_id: str) -> dict[str, Any]:
    batch = db.get_batch(batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="批次不存在")
    batch["documents"] = db.list_documents(batch_id=batch_id)
    return batch


@router.get("/{batch_id}/events")
async def batch_events(batch_id: str) -> StreamingResponse:
    return StreamingResponse(
        task_manager.events.stream(batch_id=batch_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
