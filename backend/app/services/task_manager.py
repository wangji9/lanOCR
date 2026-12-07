from __future__ import annotations

import asyncio
import concurrent.futures
import json
import logging
import threading
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any, AsyncIterator, Callable

from PIL import Image

from app.core.config import settings
from app.core.database import db
from app.services.ai_service import ai_service
from app.services.document_loader import ExtractedPage, extract_document_pages
from app.services.language_detector import infer_country_from_language, merge_language_distributions
from app.services.model_scheduler import model_scheduler
from app.services.ocr_engine import ocr_engine
from app.services.preprocessor import preprocess_page_worker

logger = logging.getLogger("lanocr.tasks")


class EventBus:
    """Thread-safe pub/sub bridge from worker threads to FastAPI async SSE streams."""

    def __init__(self, on_clients_changed: Callable[[int], None] | None = None) -> None:
        self._lock = threading.Lock()
        self._subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = []
        self._on_clients_changed = on_clients_changed

    @property
    def client_count(self) -> int:
        with self._lock:
            return len(self._subscribers)

    def subscribe(self) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
        with self._lock:
            self._subscribers.append((loop, queue))
            cnt = len(self._subscribers)
        if self._on_clients_changed:
            self._on_clients_changed(cnt)
        return loop, queue

    def unsubscribe(self, entry: tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]) -> None:
        with self._lock:
            if entry in self._subscribers:
                self._subscribers.remove(entry)
            cnt = len(self._subscribers)
        if self._on_clients_changed:
            self._on_clients_changed(cnt)

    def publish(self, event: dict[str, Any]) -> None:
        with self._lock:
            subs = list(self._subscribers)
        for loop, queue in subs:
            try:
                loop.call_soon_threadsafe(self._safe_put, queue, event)
            except RuntimeError:
                pass

    @staticmethod
    def _safe_put(queue: asyncio.Queue[dict[str, Any]], event: dict[str, Any]) -> None:
        if queue.full():
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            pass

    async def stream(
        self, batch_id: str | None = None, doc_id: str | None = None, owner_id: str | None = None
    ) -> AsyncIterator[str]:
        sub = self.subscribe()
        _, queue = sub
        try:
            yield f"data: {json.dumps({'type': 'connected'}, ensure_ascii=False)}\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    if owner_id:
                        ev_owner = event.get("owner_id")
                        if not ev_owner or ev_owner != owner_id:
                            continue
                    if batch_id and event.get("batch_id") != batch_id:
                        continue
                    if doc_id and event.get("document_id") != doc_id:
                        continue
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            self.unsubscribe(sub)


class OCRTaskManager:
    """
    Hybrid multi-process + multi-thread document processing scheduler:
    - ProcessPoolExecutor: parallel CPU-bound image preprocessing across pages & documents
    - ThreadPoolExecutor: concurrent document orchestration, mini-batch OCR & automatic Chinese translation
    """

    def __init__(self) -> None:
        self._disconnect_lock = threading.Lock()
        self._disconnect_timer: threading.Timer | None = None
        self.events = EventBus(on_clients_changed=self._on_sse_clients_changed)
        self._preprocess_pool: concurrent.futures.ProcessPoolExecutor | None = None
        self._doc_pool: concurrent.futures.ThreadPoolExecutor | None = None
        self._ai_pool: concurrent.futures.ThreadPoolExecutor | None = None
        self._page_ocr_pool: concurrent.futures.ThreadPoolExecutor | None = None
        self._active_lock = threading.Lock()
        self._active_jobs: set[str] = set()
        self._active_trans: set[str] = set()
        self._paused_docs: set[str] = set()
        self._pause_all: bool = False
        self._queued_doc_futs: dict[str, concurrent.futures.Future] = {}
        self._queued_ai_futs: dict[str, concurrent.futures.Future] = {}
        self._idle_stop = threading.Event()
        self._idle_thread: threading.Thread | None = None
        self._recovered_on_boot = False

    def start(self) -> None:
        if self._preprocess_pool is None:
            self._preprocess_pool = concurrent.futures.ProcessPoolExecutor(
                max_workers=max(1, settings.preprocess_processes)
            )
        if self._doc_pool is None:
            # Keep concurrent OCR doc workers bounded so local GPU memory stays predictable
            doc_workers = max(2, min(4, settings.ocr_workers))
            self._doc_pool = concurrent.futures.ThreadPoolExecutor(
                max_workers=doc_workers,
                thread_name_prefix="lanocr-doc",
            )
        if self._ai_pool is None:
            # Dedicated single-lane Ollama coordinator prevents cross-doc hy-mt <-> qwen3 thrashing
            self._ai_pool = concurrent.futures.ThreadPoolExecutor(
                max_workers=1,
                thread_name_prefix="lanocr-ai",
            )
        if self._page_ocr_pool is None:
            self._page_ocr_pool = concurrent.futures.ThreadPoolExecutor(
                max_workers=max(4, settings.pipeline_pool_size * 2),
                thread_name_prefix="lanocr-page",
            )
        if self._idle_thread is None or not self._idle_thread.is_alive():
            self._idle_stop.clear()
            self._idle_thread = threading.Thread(
                target=self._vram_idle_watcher, name="lanocr-vram-gc", daemon=True
            )
            self._idle_thread.start()
        logger.info(
            "TaskManager started: preprocess_processes=%d, ocr_workers=%d, pipeline_pool=%d",
            settings.preprocess_processes,
            max(2, min(4, settings.ocr_workers)),
            settings.pipeline_pool_size,
        )
        if not self._recovered_on_boot:
            self._recovered_on_boot = True
            self._recover_interrupted_jobs()
            from app.services import tunnel_manager

            threading.Thread(target=tunnel_manager.reconcile_on_boot, name="lanocr-tunnel-sync", daemon=True).start()

    def _recover_interrupted_jobs(self) -> None:
        """Deduplicate stale queued copies and resume interrupted OCR/translation/summary jobs on startup."""
        try:
            dedup = db.deduplicate_queued_documents()
            if dedup.get("removed"):
                logger.info("Startup deduplication removed %d redundant queued doc(s)", dedup["removed"])
            for d in db.list_documents():
                if d.get("status") in ("queued", "processing"):
                    logger.info("Resuming interrupted OCR pipeline for %s (%s)", d["id"], d["filename"])
                    self.submit_document(d["id"], force_reocr=False)
                elif d.get("status") == "completed":
                    tr_st = d.get("translation_status")
                    if tr_st == "translating" or (settings.auto_translate_zh and tr_st == "none"):
                        logger.info("Resuming interrupted translation/summary for %s (%s)", d["id"], d["filename"])
                        self.submit_translation(d["id"], force=False)
        except Exception as exc:
            logger.warning("Interrupted job recovery skipped: %s", exc)

    def _cancel_disconnect_release(self) -> None:
        with self._disconnect_lock:
            if self._disconnect_timer is not None:
                self._disconnect_timer.cancel()
                self._disconnect_timer = None

    def _on_sse_clients_changed(self, client_count: int) -> None:
        if client_count > 0:
            self._cancel_disconnect_release()
        else:
            self.schedule_disconnect_release(18.0)

    def schedule_disconnect_release(self, delay_sec: float = 18.0) -> None:
        """Schedule full project VRAM release shortly after all browser pages close (ignores quick refreshes)."""
        auto_rel = db.get_setting("auto_release_vram", "true") == "true"
        if not auto_rel:
            return
        with self._disconnect_lock:
            if self._disconnect_timer is not None:
                self._disconnect_timer.cancel()
            timer = threading.Timer(delay_sec, self._run_disconnect_release)
            timer.daemon = True
            self._disconnect_timer = timer
            timer.start()

    def _run_disconnect_release(self) -> None:
        with self._disconnect_lock:
            self._disconnect_timer = None
        auto_rel = db.get_setting("auto_release_vram", "true") == "true"
        if not auto_rel or self.events.client_count > 0 or self.active_job_count > 0:
            return
        if ocr_engine.is_vram_sleeping():
            return
        res = self.release_all_vram(scope="all")
        if res.get("released"):
            logger.info("All browser clients disconnected: auto-released project GPU VRAM (%s)", res.get("message"))

    def shutdown(self) -> None:
        self._cancel_disconnect_release()
        self._idle_stop.set()
        for pool in (self._doc_pool, self._ai_pool, self._page_ocr_pool, self._preprocess_pool):
            if pool is not None:
                pool.shutdown(wait=False, cancel_futures=True)
        self._doc_pool = None
        self._ai_pool = None
        self._page_ocr_pool = None
        self._preprocess_pool = None

    def release_all_vram(self, scope: str = "all") -> dict[str, Any]:
        if self.active_job_count > 0:
            return {
                "released": False,
                "pipelines_freed": 0,
                "vllm_slept": False,
                "ollama_unloaded": False,
                "message": f"当前仍有 {self.active_job_count} 个解析/翻译任务运行中，暂不释放显存。",
            }
        freed = 0
        vllm_stopped = False
        ollama_unloaded = False
        if scope in ("all", "layout", "vllm"):
            freed, vllm_stopped = ocr_engine.release_vram(stop_vllm=(scope in ("all", "vllm")))
        if scope in ("all", "ollama"):
            ollama_unloaded = ai_service.release_ollama_vram()

        parts: list[str] = []
        if freed:
            parts.append(f"已释放 {freed} 个版面分析子进程")
        if vllm_stopped:
            parts.append("OCR 视觉引擎容器已停止并清空显存")
        if ollama_unloaded:
            parts.append("本地大模型显存已卸载")
        msg = "；".join(parts) if parts else "所选组件显存已处于空闲释放状态"
        return {
            "released": True,
            "pipelines_freed": freed,
            "vllm_slept": vllm_stopped,
            "ollama_unloaded": ollama_unloaded,
            "message": msg,
        }

    def _vram_idle_watcher(self) -> None:
        while not self._idle_stop.wait(20.0):
            try:
                auto_rel = db.get_setting("auto_release_vram", "true") == "true"
                if not auto_rel or self.active_job_count > 0:
                    continue
                idle_limit = float(db.get_setting("vram_idle_seconds", str(settings.vram_idle_release_seconds)) or settings.vram_idle_release_seconds)
                if idle_limit <= 0:
                    continue
                idle_sec = min(ocr_engine.idle_seconds, ai_service.idle_seconds)
                if idle_sec >= idle_limit and not ocr_engine.is_vram_sleeping():
                    res = self.release_all_vram(scope="all")
                    if res["released"]:
                        logger.info("Auto-released idle GPU VRAM (idle=%.0fs): %s", idle_sec, res["message"])
            except Exception as exc:
                logger.debug("VRAM idle watcher error: %s", exc)

    @property
    def active_job_count(self) -> int:
        with self._active_lock:
            return len(self._active_jobs) + len(self._active_trans)

    def should_pause(self, doc_id: str) -> bool:
        with self._active_lock:
            return self._pause_all or (doc_id in self._paused_docs)

    def submit_document(self, doc_id: str, force_reocr: bool = False) -> None:
        self.start()
        assert self._doc_pool is not None
        with self._active_lock:
            self._pause_all = False
            self._paused_docs.discard(doc_id)
            if doc_id in self._active_jobs:
                return
            self._active_jobs.add(doc_id)
            fut = self._doc_pool.submit(self._run_document_pipeline, doc_id, force_reocr)
            self._queued_doc_futs[doc_id] = fut

    def submit_translation(self, doc_id: str, force: bool = False) -> None:
        self.start()
        assert self._ai_pool is not None
        with self._active_lock:
            self._pause_all = False
            self._paused_docs.discard(doc_id)
            if doc_id in self._active_trans:
                return
            self._active_trans.add(doc_id)
            fut = self._ai_pool.submit(self._run_translation_only, doc_id, force)
            self._queued_ai_futs[doc_id] = fut

    def pause_document(self, doc_id: str) -> dict[str, Any] | None:
        doc = db.get_document(doc_id)
        if not doc:
            return None
        with self._active_lock:
            self._paused_docs.add(doc_id)
            dfut = self._queued_doc_futs.get(doc_id)
            if dfut and dfut.cancel():
                self._active_jobs.discard(doc_id)
            afut = self._queued_ai_futs.get(doc_id)
            if afut and afut.cancel():
                self._active_trans.discard(doc_id)
        updates: dict[str, Any] = {}
        if doc.get("status") != "completed":
            updates["status"] = "paused"
            updates["stage"] = "已暂停，可随时断点续跑"
        elif doc.get("translation_status") == "translating":
            updates["translation_status"] = "paused"
        updated = db.update_document(doc_id, **updates) if updates else doc
        self._emit_doc_update(doc_id, event_type="doc_paused")
        return updated

    def resume_document(self, doc_id: str, force_reocr: bool = False) -> dict[str, Any] | None:
        doc = db.get_document(doc_id)
        if not doc:
            return None
        with self._active_lock:
            self._pause_all = False
            self._paused_docs.discard(doc_id)
        if force_reocr or doc.get("status") != "completed":
            doc = db.update_document(
                doc_id,
                status="queued",
                stage="断点续跑排队中",
                error_message="",
            )
            self.submit_document(doc_id, force_reocr=force_reocr)
            self._emit_doc_update(doc_id)
            return doc

        # OCR already completed: resume unfinished translation & summaries cleanly without re-OCR
        self.start()
        assert self._ai_pool is not None
        is_local_ai = ai_service.resolve_runtime_llm("translate")["is_local"]
        with self._active_lock:
            if doc_id not in self._active_trans:
                self._active_trans.add(doc_id)
                fut = self._ai_pool.submit(
                    self._finalize_parallel_ai,
                    doc_id,
                    [],
                    [],
                    doc.get("page_count", 0),
                    is_local_ai,
                )
                self._queued_ai_futs[doc_id] = fut
        return db.get_document(doc_id)

    def pause_all_tasks(self, owner_id: str | None = None) -> dict[str, int]:
        docs = db.list_documents(owner_id=owner_id)
        doc_ids = {d["id"] for d in docs}
        with self._active_lock:
            if owner_id is None:
                self._pause_all = True
            cancelled_ocr = 0
            for did, fut in list(self._queued_doc_futs.items()):
                if did in doc_ids and fut.cancel():
                    cancelled_ocr += 1
                    self._active_jobs.discard(did)
            for did, fut in list(self._queued_ai_futs.items()):
                if did in doc_ids and fut.cancel():
                    self._active_trans.discard(did)
        paused_docs = 0
        for d in docs:
            if d.get("status") in ("queued", "processing"):
                self._paused_docs.add(d["id"])
                if d.get("status") == "queued":
                    db.update_document(d["id"], status="paused", stage="已暂停，可随时断点续跑")
                    paused_docs += 1
                    self._emit_doc_update(d["id"], event_type="doc_paused")
            elif d.get("translation_status") == "translating":
                self._paused_docs.add(d["id"])
        self.events.publish({"type": "tasks_paused", "owner_id": owner_id or "", "cancelled": cancelled_ocr, "paused": paused_docs})
        return {"paused": paused_docs + cancelled_ocr}

    def resume_all_tasks(self, owner_id: str | None = None) -> dict[str, int]:
        docs = db.list_documents(owner_id=owner_id)
        doc_ids = {d["id"] for d in docs}
        with self._active_lock:
            if owner_id is None:
                self._pause_all = False
                self._paused_docs.clear()
            else:
                for did in doc_ids:
                    self._paused_docs.discard(did)
        resumed = 0
        for d in docs:
            st = d.get("status")
            tr = d.get("translation_status")
            if st in ("paused", "failed", "queued", "processing"):
                self.resume_document(d["id"], force_reocr=False)
                resumed += 1
            elif st == "completed" and tr in ("paused", "failed"):
                self.resume_document(d["id"], force_reocr=False)
                resumed += 1
        self.events.publish({"type": "tasks_resumed", "owner_id": owner_id or "", "resumed": resumed})
        return {"resumed": resumed}

    def _run_translation_only(self, doc_id: str, force: bool = False) -> None:
        try:
            def _on_prog(_done: int, _total: int, _pct: float) -> None:
                self._emit_doc_update(doc_id, event_type="doc_page_translated")

            ai_service.translate_document(
                doc_id,
                force=force,
                progress_cb=_on_prog,
                should_pause=lambda: self.should_pause(doc_id),
            )
            self._emit_doc_update(doc_id, event_type="doc_translated")
            if not self.should_pause(doc_id):
                from app.services.kg_service import kg_service

                kg_service.sync_single_doc_hook(doc_id)
        except Exception as exc:
            logger.warning("Async translation failed for %s: %s", doc_id, exc)
            db.update_document(doc_id, translation_status="failed")
            self._emit_doc_update(doc_id)
        finally:
            model_scheduler.release_translation(doc_id, is_local=ai_service.resolve_runtime_llm("translate")["is_local"])
            with self._active_lock:
                self._active_trans.discard(doc_id)
                self._queued_ai_futs.pop(doc_id, None)

    def _finalize_parallel_ai(
        self,
        doc_id: str,
        page_trans_futures: list[concurrent.futures.Future],
        page_sum_futures: list[concurrent.futures.Future],
        total_pages: int = 0,
        is_local_ai: bool = True,
    ) -> None:
        """Seamlessly hand off GPU from OCR -> Translation (HY-MT1.5-7B) -> Summaries (Qwen3-4B)."""
        try:
            pause_fn = lambda: self.should_pause(doc_id)
            if pause_fn():
                doc = db.get_document(doc_id)
                if doc and doc.get("translation_status") == "translating":
                    db.update_document(doc_id, translation_status="paused")
                    self._emit_doc_update(doc_id, event_type="doc_paused")
                return

            if is_local_ai:
                if settings.auto_translate_zh:
                    try:
                        ai_service.translate_document(
                            doc_id,
                            force=False,
                            progress_cb=lambda _d, _t, _p: self._emit_doc_update(doc_id, event_type="doc_page_translated"),
                            should_pause=pause_fn,
                        )
                        self._emit_doc_update(doc_id, event_type="doc_translated")
                    except Exception as exc:
                        logger.warning("Scheduled document translation failed for %s: %s", doc_id, exc)
                        db.update_document(doc_id, translation_status="failed")
                        self._emit_doc_update(doc_id)
                    finally:
                        model_scheduler.release_translation(doc_id, is_local=True)

                if pause_fn():
                    return

                try:
                    ai_service.generate_summaries(doc_id, "page", force=False, should_pause=pause_fn)
                except Exception as exc:
                    logger.warning("Scheduled page summary failed for %s: %s", doc_id, exc)
            else:
                trans_failed = 0
                total_tr = max(1, total_pages or len(page_trans_futures))
                done_tr = 0
                for fut in concurrent.futures.as_completed(page_trans_futures):
                    try:
                        fut.result()
                    except Exception as exc:
                        trans_failed += 1
                        logger.warning("Pipelined page translation error for %s: %s", doc_id, exc)
                    done_tr += 1
                    pct = round((done_tr / total_tr) * 100.0, 1)
                    db.update_document(
                        doc_id,
                        translated_pages=done_tr,
                        translation_progress=pct,
                    )
                    if done_tr % max(1, total_tr // 25) == 0 or done_tr == total_tr:
                        self._emit_doc_update(doc_id, event_type="doc_page_translated")

                if settings.auto_translate_zh:
                    status = "completed" if trans_failed < max(1, len(page_trans_futures)) or not page_trans_futures else "failed"
                    db.update_document(
                        doc_id,
                        translation_status=status,
                        translated_pages=len(page_trans_futures),
                        translation_progress=100.0 if status == "completed" else round((done_tr / total_tr) * 100.0, 1),
                    )
                    self._emit_doc_update(doc_id, event_type="doc_translated")

                for fut in concurrent.futures.as_completed(page_sum_futures):
                    try:
                        fut.result()
                    except Exception as exc:
                        logger.warning("Pipelined page summary error for %s: %s", doc_id, exc)

                try:
                    ai_service.generate_summaries(doc_id, "page", force=False, should_pause=pause_fn)
                except Exception as exc:
                    logger.warning("Page summary backfill error for %s: %s", doc_id, exc)

            if pause_fn():
                return

            # Compute document & section summaries cleanly (sequentially on local GPU, cached if present)
            for sc in ("document", "section"):
                if pause_fn():
                    break
                try:
                    ai_service.generate_summaries(doc_id, sc, force=False, should_pause=pause_fn)
                except Exception as exc:
                    logger.warning("High-level summary (%s) error for %s: %s", sc, doc_id, exc)
            self._emit_doc_update(doc_id, event_type="doc_summaries_ready")
            if not pause_fn():
                from app.services.kg_service import kg_service

                kg_service.sync_single_doc_hook(doc_id)
        except Exception as exc:
            logger.warning("Parallel AI finalization error for %s: %s", doc_id, exc)
        finally:
            with self._active_lock:
                self._active_trans.discard(doc_id)
                self._queued_ai_futs.pop(doc_id, None)

    def _emit_doc_update(self, doc_id: str, event_type: str = "doc_progress") -> None:
        doc = db.get_document(doc_id)
        if not doc:
            return
        batch = db.get_batch(doc["batch_id"])
        self.events.publish(
            {
                "type": event_type,
                "owner_id": doc.get("owner_id", ""),
                "document_id": doc_id,
                "batch_id": doc["batch_id"],
                "document": doc,
                "batch": batch,
            }
        )

    def _mark_paused(self, doc_id: str, stage: str = "已暂停，可随时断点续跑") -> None:
        db.update_document(doc_id, status="paused", stage=stage)
        self._emit_doc_update(doc_id, event_type="doc_paused")

    def _run_document_pipeline(self, doc_id: str, force_reocr: bool = False) -> None:
        t0 = time.perf_counter()
        try:
            doc = db.get_document(doc_id)
            if not doc:
                return
            if self.should_pause(doc_id):
                self._mark_paused(doc_id)
                return

            work_dir = settings.work_dir / doc_id
            work_dir.mkdir(parents=True, exist_ok=True)
            if force_reocr:
                db.clear_document_results(doc_id)

            completed_page_indices = set() if force_reocr else db.get_completed_page_indices(doc_id)

            # Stage 1: Format conversion & page rasterization (reuse existing extracted pages on resume)
            db.update_document(
                doc_id,
                status="processing",
                stage="断点恢复检查" if completed_page_indices else "文档解析与分页",
                progress=8.0 if not completed_page_indices else round(32.0 + (len(completed_page_indices) / max(1, doc.get("page_count") or 1)) * 62.0, 2),
                error_message="",
            )
            self._emit_doc_update(doc_id)

            extracted_pages: list[ExtractedPage] = []
            cached_count = int(doc.get("page_count") or 0)
            pages_dir = work_dir / "pages"
            if not force_reocr and cached_count > 0:
                cached_origs = [pages_dir / f"page_{i:04d}_orig.png" for i in range(cached_count)]
                if all(p.exists() and p.stat().st_size > 0 for p in cached_origs):
                    hint_q = "electronic" if doc.get("detected_quality") == "electronic" else "unknown"
                    for i, op in enumerate(cached_origs):
                        with Image.open(op) as im:
                            w, h = im.size
                        extracted_pages.append(
                            ExtractedPage(
                                page_index=i,
                                original_image_path=str(op),
                                width=w,
                                height=h,
                                hint_quality=hint_q,
                            )
                        )
            if not extracted_pages:
                extracted_pages = extract_document_pages(doc["source_path"], str(work_dir))
                if not extracted_pages:
                    raise RuntimeError("未能从文档中提取有效页面")

            page_count = len(extracted_pages)
            if self.should_pause(doc_id):
                db.update_document(doc_id, page_count=page_count)
                self._mark_paused(doc_id)
                return

            db.update_document(
                doc_id,
                page_count=page_count,
                processed_pages=len(completed_page_indices),
                stage="多进程图像质量检测与预处理",
                progress=15.0 if not completed_page_indices else round(32.0 + (len(completed_page_indices) / max(1, page_count)) * 62.0, 2),
            )
            self._emit_doc_update(doc_id)

            # Stage 2: Multi-process image preprocessing (reuse existing prep images when valid)
            pre_results: list[dict[str, Any]] = []
            pre_tasks = []
            for p in extracted_pages:
                pre_path = pages_dir / f"page_{p.page_index:04d}_prep.png"
                if not force_reocr and pre_path.exists() and pre_path.stat().st_size > 0:
                    pre_results.append(
                        {
                            "page_index": p.page_index,
                            "original_image_path": p.original_image_path,
                            "preprocessed_image_path": str(pre_path),
                            "detected_quality": doc.get("detected_quality") or p.hint_quality or "unknown",
                            "preprocess_ops": [],
                        }
                    )
                else:
                    pre_tasks.append(
                        {
                            "page_index": p.page_index,
                            "original_image_path": p.original_image_path,
                            "preprocessed_image_path": str(pre_path),
                            "preprocess_mode": doc["preprocess_mode"],
                            "hint_quality": p.hint_quality,
                        }
                    )

            if pre_tasks:
                assert self._preprocess_pool is not None
                futures = [self._preprocess_pool.submit(preprocess_page_worker, t) for t in pre_tasks]
                completed_pre = len(pre_results)
                for fut in concurrent.futures.as_completed(futures):
                    pre_results.append(fut.result())
                    completed_pre += 1
                    if completed_pre % max(1, page_count // 10) == 0 or completed_pre == page_count:
                        pct = max(15.0 + (completed_pre / page_count) * 15.0, 32.0 if completed_page_indices else 0.0)
                        db.update_document(doc_id, progress=round(pct, 2))
                        self._emit_doc_update(doc_id)

            if self.should_pause(doc_id):
                self._mark_paused(doc_id)
                return

            pre_results.sort(key=lambda r: r["page_index"])
            quality_counts = Counter(r["detected_quality"] for r in pre_results)
            dominant_quality = quality_counts.most_common(1)[0][0] if quality_counts else "unknown"

            pending_pre = [pr for pr in pre_results if pr["page_index"] not in completed_page_indices]
            processed_pages = len(completed_page_indices)
            pr_by_index = {pr["page_index"]: pr for pr in pre_results}

            db.update_document(
                doc_id,
                detected_quality=dominant_quality,
                stage="PaddleOCR-VL-1.8 识别与版面分析",
                progress=round(32.0 + (processed_pages / max(1, page_count)) * 62.0, 2),
            )
            self._emit_doc_update(doc_id)

            # Stage 3: Windowed mini-batch OCR on unfinished pages only (checkpoint-resumable)
            is_local_ai = ai_service.resolve_runtime_llm("translate")["is_local"]
            page_trans_futures: list[concurrent.futures.Future] = []
            page_sum_futures: list[concurrent.futures.Future] = []
            if settings.auto_translate_zh and doc.get("translation_status") != "completed":
                db.update_document(doc_id, translation_status="translating")

            if pending_pre:
                model_scheduler.acquire_ocr(doc_id)
                batch_size = max(1, min(4, settings.ocr_batch_size))
                chunks = [pending_pre[i : i + batch_size] for i in range(0, len(pending_pre), batch_size)]
                assert self._page_ocr_pool is not None
                window_size = max(1, settings.pipeline_pool_size)

                for w_start in range(0, len(chunks), window_size):
                    if self.should_pause(doc_id):
                        self._mark_paused(doc_id)
                        return

                    win_chunks = chunks[w_start : w_start + window_size]
                    batch_futures = {
                        self._page_ocr_pool.submit(
                            ocr_engine.parse_pages_batch,
                            [item["preprocessed_image_path"] for item in ch],
                            [item["page_index"] for item in ch],
                        ): ch
                        for ch in win_chunks
                    }

                    for fut in concurrent.futures.as_completed(batch_futures):
                        parsed_list = fut.result()
                        for parsed in parsed_list:
                            pr = pr_by_index[parsed.page_index]
                            page_id = str(uuid.uuid4())

                            db.upsert_page(
                                page_id=page_id,
                                document_id=doc_id,
                                page_index=parsed.page_index,
                                width=parsed.width,
                                height=parsed.height,
                                original_image_path=pr["original_image_path"],
                                preprocessed_image_path=pr["preprocessed_image_path"],
                                detected_quality=pr["detected_quality"],
                                preprocess_ops=pr["preprocess_ops"],
                                primary_language=parsed.primary_language,
                                languages=parsed.languages,
                                markdown_content=parsed.markdown_content,
                                status="completed",
                            )

                            block_records = [
                                {
                                    "id": b.id,
                                    "page_id": page_id,
                                    "document_id": doc_id,
                                    "page_index": parsed.page_index,
                                    "block_order": b.block_order,
                                    "block_label": b.block_label,
                                    "bbox": b.bbox,
                                    "polygon": b.polygon,
                                    "content": b.content,
                                    "edited_content": None,
                                    "translated_content": "",
                                    "language_code": b.language_code,
                                    "language_name": b.language_name,
                                    "language_native": b.language_native,
                                    "confidence": b.confidence,
                                    "image_path": b.image_path,
                                }
                                for b in parsed.blocks
                            ]
                            db.insert_blocks(block_records)

                            if not is_local_ai:
                                if settings.auto_translate_zh:
                                    page_trans_futures.append(
                                        ai_service._page_trans_pool.submit(
                                            ai_service.translate_blocks_subset, page_id, block_records
                                        )
                                    )
                                page_sum_futures.append(
                                    ai_service._summary_pool.submit(
                                        ai_service.summarize_single_page, doc_id, parsed.page_index, block_records
                                    )
                                )

                            processed_pages += 1

                        pct = 32.0 + (processed_pages / page_count) * 62.0  # 32% -> 94%
                        done_tr_now = sum(1 for f in page_trans_futures if f.done())
                        tr_pct = round((done_tr_now / max(1, page_count)) * 100.0, 1) if page_trans_futures else doc.get("translation_progress", 0.0)
                        db.update_document(
                            doc_id,
                            processed_pages=processed_pages,
                            progress=round(pct, 2),
                            translated_pages=done_tr_now if page_trans_futures else doc.get("translated_pages", 0),
                            translation_progress=tr_pct,
                        )
                        self._emit_doc_update(doc_id)

            # Stage 4: Language & country aggregation across all saved pages + OCR completion
            all_pages = db.get_document_pages_with_blocks(doc_id)
            doc_lang_dists = [p["languages"] for p in all_pages if p.get("languages")]
            total_blocks = sum(len(p.get("blocks", [])) for p in all_pages)
            merged_langs = merge_language_distributions(doc_lang_dists)
            primary_lang = merged_langs[0]["code"] if merged_langs else ""
            inferred_country = doc.get("country") or infer_country_from_language(primary_lang)
            elapsed = round(time.perf_counter() - t0, 2)
            pages_per_sec = round(page_count / max(elapsed, 0.01), 2)

            db.update_document(
                doc_id,
                status="completed",
                stage="识别完成",
                progress=100.0,
                processed_pages=page_count,
                primary_language=primary_lang,
                country=inferred_country,
                languages=merged_langs,
                metrics={
                    "elapsed_seconds": elapsed,
                    "pages_per_second": pages_per_sec,
                    "total_blocks": total_blocks,
                },
            )
            self._emit_doc_update(doc_id, event_type="doc_completed")

            # Release OCR layout GPU memory seamlessly before launching translation/summary LLMs
            model_scheduler.release_ocr(doc_id)

            # Stage 5: Hand off to dedicated AI coordinator pool (no GPU ping-pong across docs)
            assert self._ai_pool is not None
            with self._active_lock:
                self._active_trans.add(doc_id)
                afut = self._ai_pool.submit(
                    self._finalize_parallel_ai,
                    doc_id,
                    page_trans_futures,
                    page_sum_futures,
                    page_count,
                    is_local_ai,
                )
                self._queued_ai_futs[doc_id] = afut

        except Exception as exc:
            logger.exception("Document pipeline failed for %s: %s", doc_id, exc)
            db.update_document(
                doc_id,
                status="failed",
                stage="识别失败（可点击继续断点续跑）",
                error_message=str(exc),
            )
            self._emit_doc_update(doc_id, event_type="doc_failed")
        finally:
            model_scheduler.release_ocr(doc_id)
            with self._active_lock:
                self._active_jobs.discard(doc_id)
                self._queued_doc_futs.pop(doc_id, None)


task_manager = OCRTaskManager()
