from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.core.auth import require_current_user
from app.core.database import db
from app.models.schemas import BatchOut
from app.services.task_manager import task_manager

router = APIRouter(prefix="/batches", tags=["batches"])


@router.get("", response_model=list[BatchOut])
def list_batches(user: dict[str, Any] = Depends(require_current_user)) -> list[dict[str, Any]]:
    batches = db.list_batches(limit=40, owner_id=user["id"])
    for b in batches:
        b["documents"] = db.list_documents(batch_id=b["id"], owner_id=user["id"])
    return batches


@router.get("/{batch_id}", response_model=BatchOut)
def get_batch(batch_id: str, user: dict[str, Any] = Depends(require_current_user)) -> dict[str, Any]:
    batch = db.get_batch(batch_id, owner_id=user["id"])
    if not batch:
        raise HTTPException(status_code=404, detail="批次不存在")
    batch["documents"] = db.list_documents(batch_id=batch_id, owner_id=user["id"])
    return batch


@router.get("/{batch_id}/events")
async def batch_events(batch_id: str, user: dict[str, Any] = Depends(require_current_user)) -> StreamingResponse:
    batch = db.get_batch(batch_id, owner_id=user["id"])
    if not batch:
        raise HTTPException(status_code=404, detail="批次不存在")
    return StreamingResponse(
        task_manager.events.stream(batch_id=batch_id, owner_id=user["id"]),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
