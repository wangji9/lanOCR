from __future__ import annotations

import base64
import functools
import logging
import multiprocessing
import queue
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

from app.core.config import settings
from app.services import gpu_monitor
from app.services.language_detector import (
    detect_languages_in_text,
    detect_primary_language,
    merge_language_distributions,
)

logger = logging.getLogger("lanocr.engine")


@dataclass
class ParsedBlock:
    id: str
    block_order: int
    block_label: str
    bbox: list[float]  # [x1, y1, x2, y2] in pixel coordinates
    polygon: list[list[float]]
    content: str
    language_code: str = ""
    language_name: str = ""
    language_native: str = ""
    confidence: float = 1.0
    image_path: str = ""


@dataclass
class ParsedPage:
    page_index: int
    width: int
    height: int
    markdown_content: str
    blocks: list[ParsedBlock] = field(default_factory=list)
    primary_language: str = ""
    languages: list[dict[str, Any]] = field(default_factory=list)


def _normalize_label(raw_label: str) -> str:
    label = (raw_label or "text").strip().lower()
    mapping = {
        "doc_title": "doc_title",
        "title": "doc_title",
        "paragraph_title": "section_title",
        "sub_title": "section_title",
        "section_title": "section_title",
        "text": "text",
        "content": "text",
        "table": "table",
        "display_formula": "formula",
        "inline_formula": "formula",
        "formula": "formula",
        "equation": "formula",
        "figure": "figure",
        "image": "figure",
        "chart": "chart",
        "seal": "seal",
        "header": "header",
        "footer": "footer",
        "footnote": "footnote",
        "reference": "text",
        "caption": "caption",
        "figure_title": "caption",
        "table_title": "caption",
        "abstract": "text",
    }
    return mapping.get(label, label)


def _to_float_list(val: Any) -> list[float]:
    if val is None:
        return [0.0, 0.0, 0.0, 0.0]
    if hasattr(val, "tolist"):
        val = val.tolist()
    if isinstance(val, (list, tuple)) and len(val) >= 4:
        return [round(float(x), 2) for x in val[:4]]
    return [0.0, 0.0, 0.0, 0.0]


def _to_polygon(val: Any, bbox: list[float]) -> list[list[float]]:
    if val is not None:
        if hasattr(val, "tolist"):
            val = val.tolist()
        if isinstance(val, (list, tuple)) and len(val) >= 4:
            pts: list[list[float]] = []
            for p in val:
                if hasattr(p, "tolist"):
                    p = p.tolist()
                if isinstance(p, (list, tuple)) and len(p) >= 2:
                    pts.append([round(float(p[0]), 2), round(float(p[1]), 2)])
            if len(pts) >= 4:
                return pts
    x1, y1, x2, y2 = bbox
    return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]


def _extract_res_dict(res: Any) -> dict[str, Any]:
    if isinstance(res, dict):
        return res
    for attr in ("json", "res", "_res"):
        val = getattr(res, attr, None)
        if isinstance(val, dict):
            if "res" in val and isinstance(val["res"], dict):
                return val["res"]
            return val
    if hasattr(res, "to_dict"):
        d = res.to_dict()
        if isinstance(d, dict):
            return d.get("res", d)
    return {}


@functools.lru_cache(maxsize=1)
def is_paddle_cuda_available() -> bool:
    try:
        import paddle

        return bool(paddle.is_compiled_with_cuda())
    except Exception:
        return False


def _assemble_markdown(blocks: list[ParsedBlock]) -> str:
    parts: list[str] = []
    for b in blocks:
        if b.block_label == "doc_title":
            parts.append(f"# {b.content}")
        elif b.block_label == "section_title":
            parts.append(f"## {b.content}")
        elif b.block_label == "formula":
            txt = b.content.strip()
            if not txt.startswith("$$"):
                parts.append(f"$$\n{txt}\n$$")
            else:
                parts.append(txt)
        else:
            parts.append(b.content)
    return "\n\n".join(parts)


def _crop_block_image(
    src_img: Image.Image,
    figures_dir: Path,
    page_index: int,
    block_idx: int,
    bbox: list[float],
    width: int,
    height: int,
) -> str:
    if len(bbox) < 4 or width <= 0 or height <= 0:
        return ""
    x1 = max(0, int(bbox[0]) - 4)
    y1 = max(0, int(bbox[1]) - 4)
    x2 = min(width, int(bbox[2]) + 4)
    y2 = min(height, int(bbox[3]) + 4)
    if (x2 - x1) < 16 or (y2 - y1) < 16:
        return ""
    figures_dir.mkdir(parents=True, exist_ok=True)
    out_path = figures_dir / f"p{page_index:04d}_b{block_idx:03d}.png"
    try:
        crop = src_img.crop((x1, y1, x2, y2))
        crop.save(out_path, format="PNG")
        return str(out_path)
    except Exception:
        return ""


def _build_parsed_page_obj(
    res: Any,
    page_index: int,
    width: int,
    height: int,
    source_image_path: str = "",
) -> ParsedPage:
    data = _extract_res_dict(res)
    raw_blocks = data.get("parsing_res_list") or []

    md_text = ""
    if hasattr(res, "markdown"):
        md_obj = res.markdown
        if isinstance(md_obj, dict):
            md_text = str(md_obj.get("markdown_texts", "") or "")
        elif isinstance(md_obj, str):
            md_text = md_obj

    blocks: list[ParsedBlock] = []
    page_lang_dists: list[list[dict[str, Any]]] = []
    src_img: Image.Image | None = None
    figures_dir = Path(source_image_path).parent.parent / "figures" if source_image_path else None

    try:
        for idx, rb in enumerate(raw_blocks):
            if hasattr(rb, "to_dict"):
                rb = rb.to_dict()
            elif not isinstance(rb, dict):
                rb = {
                    "block_order": getattr(rb, "order", idx),
                    "block_label": getattr(rb, "label", "text"),
                    "block_bbox": getattr(rb, "bbox", [0, 0, width, height]),
                    "block_polygon_points": getattr(rb, "polygon_points", None),
                    "block_content": getattr(rb, "content", ""),
                }

            label = _normalize_label(str(rb.get("block_label") or rb.get("label") or "text"))
            bbox = _to_float_list(rb.get("block_bbox") or rb.get("bbox"))
            polygon = _to_polygon(rb.get("block_polygon_points") or rb.get("polygon_points"), bbox)
            content = str(rb.get("block_content") or rb.get("content") or "").strip()
            order = int(rb.get("block_order") if rb.get("block_order") is not None else idx)

            if not content and label not in ("figure", "chart", "seal"):
                continue

            cropped_path = ""
            if source_image_path and figures_dir is not None and label in ("figure", "chart", "seal"):
                if src_img is None:
                    src_img = Image.open(source_image_path)
                cropped_path = _crop_block_image(src_img, figures_dir, page_index, idx, bbox, width, height)

            lang_dist = detect_languages_in_text(content)
            if lang_dist:
                page_lang_dists.append(lang_dist)
            lang_code, lang_name, lang_native = detect_primary_language(content)

            blocks.append(
                ParsedBlock(
                    id=str(uuid.uuid4()),
                    block_order=order,
                    block_label=label,
                    bbox=bbox,
                    polygon=polygon,
                    content=content,
                    language_code=lang_code,
                    language_name=lang_name,
                    language_native=lang_native,
                    confidence=float(rb.get("score", 1.0) or 1.0),
                    image_path=cropped_path,
                )
            )
    finally:
        if src_img is not None:
            src_img.close()

    blocks.sort(key=lambda b: b.block_order)
    for seq_idx, blk in enumerate(blocks):
        blk.block_order = seq_idx
    if not md_text:
        md_text = _assemble_markdown(blocks)

    merged_langs = merge_language_distributions(page_lang_dists)
    primary_lang = merged_langs[0]["code"] if merged_langs else ""

    return ParsedPage(
        page_index=page_index,
        width=width,
        height=height,
        markdown_content=md_text,
        blocks=blocks,
        primary_language=primary_lang,
        languages=merged_langs,
    )


def _layout_worker_main(conn: Any, cfg: dict[str, Any], worker_num: int) -> None:
    """Dedicated spawn child process holding PP-DocLayoutV4 CUDA context so termination frees 100% VRAM."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    wlog = logging.getLogger("lanocr.engine")
    pipeline = None
    init_err = ""
    try:
        import paddle
        from paddleocr import PaddleOCRVL

        device = "gpu:0" if paddle.is_compiled_with_cuda() else "cpu"
        kwargs: dict[str, Any] = {**cfg, "use_queues": True, "device": device}
        wlog.info(
            "Initializing PaddleOCRVL #%d (version=%s, device=%s, backend=%s)",
            worker_num,
            cfg.get("pipeline_version"),
            device,
            cfg.get("vl_rec_backend"),
        )
        attempts = [
            kwargs,
            {k: v for k, v in kwargs.items() if k not in ("device", "use_queues")},
            {k: v for k, v in kwargs.items() if k not in ("device", "use_queues", "use_layout_deform")},
            {
                **{k: v for k, v in kwargs.items() if k not in ("device", "use_queues", "use_layout_deform")},
                "pipeline_version": "v1.6",
            },
        ]
        for attempt in attempts:
            try:
                pipeline = PaddleOCRVL(**attempt)
                init_err = ""
                break
            except (TypeError, ValueError) as exc:
                init_err = str(exc)
            except Exception as exc:
                init_err = str(exc)
                break
    except Exception as exc:
        init_err = str(exc)

    if pipeline is None:
        conn.send(("fail", init_err or "PaddleOCRVL init failed"))
        conn.close()
        return

    conn.send(("ready", ""))
    try:
        while True:
            req = conn.recv()
            if req is None:
                break
            image_paths, page_indices, dims = req
            try:
                outputs = list(pipeline.predict(image_paths))
                if len(outputs) != len(image_paths):
                    conn.send(("err", f"expected {len(image_paths)} outputs, got {len(outputs)}"))
                    continue
                pages = [
                    _build_parsed_page_obj(
                        outputs[i],
                        page_indices[i],
                        dims[i][0],
                        dims[i][1],
                        source_image_path=image_paths[i],
                    )
                    for i in range(len(image_paths))
                ]
                conn.send(("ok", pages))
            except Exception as exc:
                conn.send(("err", str(exc)))
    except EOFError:
        pass
    finally:
        try:
            conn.close()
        except Exception:
            pass


class _LayoutWorkerHandle:
    def __init__(self, proc: Any, conn: Any) -> None:
        self.proc = proc
        self.conn = conn
        self.io_lock = threading.Lock()

    def is_alive(self) -> bool:
        return bool(self.proc is not None and self.proc.is_alive())

    def predict(self, image_paths: list[str], page_indices: list[int], dims: list[tuple[int, int]]) -> list[ParsedPage]:
        with self.io_lock:
            self.conn.send((image_paths, page_indices, dims))
            status, payload = self.conn.recv()
        if status == "ok":
            return payload
        raise RuntimeError(str(payload))

    def close(self) -> None:
        try:
            if self.proc.is_alive():
                try:
                    self.conn.send(None)
                except Exception:
                    pass
                self.proc.join(timeout=5.0)
            if self.proc.is_alive():
                self.proc.terminate()
                self.proc.join(timeout=2.0)
            if self.proc.is_alive():
                self.proc.kill()
                self.proc.join(timeout=1.0)
        except Exception:
            pass
        try:
            self.conn.close()
        except Exception:
            pass


class PaddleOCRVLEngine:
    """
    High-throughput wrapper around PaddleOCR-VL-1.8 (PP-DocLayoutV4 + vLLM-served PaddleOCR-VL-1.8-0.9B).
    Layout workers run inside reclaimable spawn subprocesses so closing/releasing frees 100% of GPU VRAM,
    including stopping/waking the vLLM container on demand.
    """

    def __init__(self) -> None:
        self._init_lock = threading.Lock()
        self._wake_lock = threading.Lock()
        self._pool: queue.Queue[_LayoutWorkerHandle] = queue.Queue()
        self._all_workers: list[_LayoutWorkerHandle] = []
        self._created = 0
        self._pipeline_error: str | None = None
        self._last_used = time.monotonic()
        self._vllm_sleeping = False
        self._mp_ctx = multiprocessing.get_context("spawn")

    def touch(self) -> None:
        self._last_used = time.monotonic()

    @property
    def idle_seconds(self) -> float:
        return max(0.0, time.monotonic() - self._last_used)

    def active_worker_pids(self) -> list[int]:
        with self._init_lock:
            return [int(w.proc.pid) for w in self._all_workers if w.is_alive() and w.proc.pid]

    def _vllm_models_url(self) -> str:
        base = settings.vl_rec_server_url.rstrip("/")
        return base + "/models" if base.endswith("/v1") else base + "/v1/models"

    def is_vram_sleeping(self) -> bool:
        vllm_running = gpu_monitor.is_vllm_container_running()
        return (not vllm_running) and len(self.active_worker_pids()) == 0

    def ensure_vllm_awake(self) -> None:
        self.touch()
        models_url = self._vllm_models_url()
        # Lock-free fast path so parallel OCR workers never serialize when vLLM is already up
        try:
            with httpx.Client(timeout=2.0) as client:
                r = client.get(models_url)
                if r.status_code == 200:
                    self._vllm_sleeping = False
                    return
        except Exception:
            pass

        with self._wake_lock:
            try:
                with httpx.Client(timeout=2.0) as client:
                    r = client.get(models_url)
                    if r.status_code == 200:
                        self._vllm_sleeping = False
                        return
            except Exception:
                pass

            if not gpu_monitor.is_vllm_container_running():
                logger.info("Starting vLLM container %s for incoming OCR job...", gpu_monitor.VLLM_CONTAINER)
                gpu_monitor.start_vllm_container()

            deadline = time.monotonic() + 90.0
            while time.monotonic() < deadline:
                try:
                    with httpx.Client(timeout=3.0) as client:
                        r = client.get(models_url)
                        if r.status_code == 200:
                            self._vllm_sleeping = False
                            logger.info("vLLM OCR engine is awake and ready.")
                            return
                except Exception:
                    pass
                time.sleep(1.0)
            logger.warning("Timed out waiting for vLLM container to become ready (%s)", models_url)

    def release_vram(self, stop_vllm: bool = False) -> tuple[int, bool]:
        """Terminate Paddle layout subprocesses (freeing ~600MB CUDA ctx) and optionally stop vLLM (~6GB)."""
        freed = 0
        with self._init_lock:
            while True:
                try:
                    self._pool.get_nowait()
                except queue.Empty:
                    break
            for w in self._all_workers:
                if w.is_alive():
                    freed += 1
                w.close()
            self._all_workers.clear()
            self._created = 0

        vllm_stopped = False
        if stop_vllm:
            vllm_stopped = gpu_monitor.stop_vllm_container(timeout_sec=8)
            self._vllm_sleeping = vllm_stopped or (not gpu_monitor.is_vllm_container_running())

        return freed, vllm_stopped

    @property
    def pool_size(self) -> int:
        return max(1, settings.pipeline_pool_size)

    def _create_worker(self) -> _LayoutWorkerHandle | None:
        cfg = {
            "pipeline_version": settings.paddle_pipeline_version,
            "vl_rec_backend": settings.vl_rec_backend,
            "vl_rec_server_url": settings.vl_rec_server_url,
            "vl_rec_api_model_name": settings.vl_rec_api_model_name,
            "vl_rec_max_concurrency": settings.vl_rec_max_concurrency,
            "use_doc_orientation_classify": settings.use_doc_orientation_classify,
            "use_doc_unwarping": settings.use_doc_unwarping,
            "use_chart_recognition": settings.use_chart_recognition,
            "use_seal_recognition": settings.use_seal_recognition,
            "use_layout_deform": settings.use_layout_deform,
        }
        parent_conn, child_conn = self._mp_ctx.Pipe()
        proc = self._mp_ctx.Process(
            target=_layout_worker_main,
            args=(child_conn, cfg, self._created + 1),
            daemon=True,
        )
        proc.start()
        child_conn.close()
        handle = _LayoutWorkerHandle(proc, parent_conn)
        try:
            if not parent_conn.poll(60.0):
                raise RuntimeError("PaddleOCRVL worker initialization timed out")
            tag, msg = parent_conn.recv()
            if tag != "ready":
                raise RuntimeError(msg or "PaddleOCRVL worker failed to initialize")
            self._pipeline_error = None
            return handle
        except Exception as exc:
            self._pipeline_error = str(exc)
            logger.warning("PaddleOCRVL worker init failed, using direct vLLM OCR: %s", exc)
            handle.close()
            return None

    def _acquire_pipeline(self) -> _LayoutWorkerHandle | None:
        if settings.ocr_engine_mode == "vllm_direct":
            return None
        while True:
            try:
                w = self._pool.get_nowait()
                if w.is_alive():
                    return w
            except queue.Empty:
                break
        with self._init_lock:
            alive_count = sum(1 for w in self._all_workers if w.is_alive())
            self._created = alive_count
            if self._created < self.pool_size:
                worker = self._create_worker()
                if worker is None:
                    return None
                self._all_workers.append(worker)
                self._created += 1
                return worker
            if self._created == 0:
                return None
        return self._pool.get()

    def _release_pipeline(self, worker: _LayoutWorkerHandle | None) -> None:
        if worker is not None and worker.is_alive():
            self._pool.put(worker)

    def check_vllm_health(self) -> tuple[bool, list[str]]:
        url = settings.vl_rec_server_url.rstrip("/") + "/models"
        try:
            with httpx.Client(timeout=4.0) as client:
                resp = client.get(url)
                if resp.status_code == 200:
                    data = resp.json()
                    models = [m.get("id", "") for m in data.get("data", []) if m.get("id")]
                    return True, models
        except Exception as exc:
            logger.debug("vLLM health check failed: %s", exc)
        return False, []

    def parse_pages_batch(self, image_paths: list[str], page_indices: list[int]) -> list[ParsedPage]:
        """Parse a batch of pages via reclaimable layout subprocesses + vLLM recognition."""
        if not image_paths:
            return []
        self.ensure_vllm_awake()

        dims: list[tuple[int, int]] = []
        for p in image_paths:
            with Image.open(p) as im:
                dims.append(im.size)

        worker = self._acquire_pipeline()
        if worker is not None:
            try:
                out = worker.predict(image_paths, page_indices, dims)
                if len(out) == len(image_paths):
                    return out
            except Exception as exc:
                logger.warning("Batch PaddleOCRVL predict error, falling back per-page: %s", exc)
            finally:
                self._release_pipeline(worker)
                self.touch()

        # Per-page resilient fallback: try layout worker per page before direct vLLM
        results: list[ParsedPage] = []
        for i, img_path in enumerate(image_paths):
            page_done = False
            p_worker = self._acquire_pipeline()
            if p_worker is not None:
                try:
                    single_out = p_worker.predict([img_path], [page_indices[i]], [dims[i]])
                    if single_out:
                        results.append(single_out[0])
                        page_done = True
                except Exception as exc:
                    logger.warning("Single-page PaddleOCRVL fallback failed on page %d: %s", page_indices[i], exc)
                finally:
                    self._release_pipeline(p_worker)
                    self.touch()
            if not page_done:
                results.append(self._parse_with_vllm_direct(img_path, page_indices[i], dims[i][0], dims[i][1]))
                self.touch()
        return results

    def parse_page(self, image_path: str, page_index: int) -> ParsedPage:
        return self.parse_pages_batch([image_path], [page_index])[0]

    def _parse_with_vllm_direct(self, image_path: str, page_index: int, width: int, height: int) -> ParsedPage:
        raw_bytes = Path(image_path).read_bytes()
        b64 = base64.b64encode(raw_bytes).decode("ascii")
        payload = {
            "model": settings.vl_rec_api_model_name,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                        {"type": "text", "text": "OCR:"},
                    ],
                }
            ],
            "temperature": 0.0,
            "max_tokens": 4096,
        }
        url = settings.vl_rec_server_url.rstrip("/") + "/chat/completions"
        text = ""
        last_exc: Exception | None = None
        for attempt in range(2):
            try:
                with httpx.Client(timeout=180.0) as client:
                    resp = client.post(url, json=payload)
                    resp.raise_for_status()
                    text = (resp.json()["choices"][0]["message"]["content"] or "").strip()
                    last_exc = None
                    break
            except Exception as exc:
                last_exc = exc
                logger.warning("Direct vLLM OCR attempt %d failed on page %d: %s", attempt + 1, page_index, exc)
                if attempt == 0:
                    self.ensure_vllm_awake()
                    time.sleep(0.8)
        if last_exc is not None:
            raise last_exc

        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        if not paragraphs and text:
            paragraphs = [text]

        blocks: list[ParsedBlock] = []
        page_lang_dists: list[list[dict[str, Any]]] = []
        n = max(len(paragraphs), 1)
        band_h = height / n

        for idx, para in enumerate(paragraphs):
            y1 = round(idx * band_h, 2)
            y2 = round((idx + 1) * band_h, 2)
            bbox = [round(width * 0.05, 2), y1, round(width * 0.95, 2), y2]
            label = "doc_title" if (idx == 0 and len(para) <= 80 and "\n" not in para) else "text"
            lang_dist = detect_languages_in_text(para)
            if lang_dist:
                page_lang_dists.append(lang_dist)
            lang_code, lang_name, lang_native = detect_primary_language(para)
            blocks.append(
                ParsedBlock(
                    id=str(uuid.uuid4()),
                    block_order=idx,
                    block_label=label,
                    bbox=bbox,
                    polygon=_to_polygon(None, bbox),
                    content=para,
                    language_code=lang_code,
                    language_name=lang_name,
                    language_native=lang_native,
                    confidence=0.98,
                )
            )

        merged_langs = merge_language_distributions(page_lang_dists)
        primary_lang = merged_langs[0]["code"] if merged_langs else ""

        return ParsedPage(
            page_index=page_index,
            width=width,
            height=height,
            markdown_content=_assemble_markdown(blocks),
            blocks=blocks,
            primary_language=primary_lang,
            languages=merged_langs,
        )


ocr_engine = PaddleOCRVLEngine()
