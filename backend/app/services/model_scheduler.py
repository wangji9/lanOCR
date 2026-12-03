from __future__ import annotations

import logging
import threading

import httpx

from app.core.config import settings
from app.services.ocr_engine import ocr_engine

logger = logging.getLogger("lanocr.scheduler")


class GPUModelScheduler:
    """
    Coordinates GPU VRAM handoff between OCR pipelines (PP-DocLayoutV4 + vLLM)
    and local Ollama LLMs (HY-MT1.5-7B translation vs Qwen3-4B summary/RAG),
    ensuring each active stage fits 100% on GPU without CPU offload or thrashing.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ocr_active: set[str] = set()
        self._translate_active: set[str] = set()
        self._current_llm_model: str = ""

    def _ollama_root(self) -> str:
        base = settings.llm_base_url.rstrip("/")
        return base[:-3] if base.endswith("/v1") else base

    def unload_ollama_models(self, keep_model: str = "") -> bool:
        """Unload local Ollama models (optionally keeping one target model) to free GPU VRAM."""
        root = self._ollama_root()
        unloaded = False
        try:
            with httpx.Client(timeout=10.0) as client:
                ps = client.get(f"{root}/api/ps")
                loaded: list[str] = []
                if ps.status_code == 200:
                    loaded = [m.get("name", "") for m in ps.json().get("models", []) if m.get("name")]
                targets = loaded or [settings.llm_model, settings.local_translate_model]
                for m in dict.fromkeys(targets):
                    if not m or (keep_model and m == keep_model):
                        continue
                    try:
                        r = client.post(f"{root}/api/generate", json={"model": m, "keep_alive": 0})
                        if r.status_code == 200:
                            unloaded = True
                    except Exception:
                        pass
        except Exception as exc:
            logger.debug("Ollama model unload skipped: %s", exc)
        if not keep_model:
            self._current_llm_model = ""
        return unloaded

    def acquire_ocr(self, doc_id: str) -> None:
        """Prepare clean GPU memory for OCR by unloading idle Ollama models first."""
        with self._lock:
            first_ocr = len(self._ocr_active) == 0
            self._ocr_active.add(doc_id)
        if first_ocr:
            if self.unload_ollama_models():
                logger.info("GPU scheduler: unloaded Ollama LLMs before OCR phase")

    def release_ocr(self, doc_id: str) -> None:
        """Release PaddleOCR layout pipelines immediately once OCR jobs finish."""
        with self._lock:
            self._ocr_active.discard(doc_id)
            idle_ocr = len(self._ocr_active) == 0
        if idle_ocr:
            freed, _ = ocr_engine.release_vram()
            if freed:
                logger.info("GPU scheduler: released %d Paddle layout pipeline(s) after OCR", freed)

    def prepare_llm(self, target_model: str, is_local: bool = True) -> None:
        """Ensure Paddle layout pipelines are freed and conflicting local LLMs are unloaded before switching."""
        if not is_local or not target_model:
            return
        with self._lock:
            idle_ocr = len(self._ocr_active) == 0
            prev = self._current_llm_model
            need_switch = bool(prev and prev != target_model)
            self._current_llm_model = target_model
        if idle_ocr and ocr_engine._created > 0:
            freed, _ = ocr_engine.release_vram()
            if freed:
                logger.info("GPU scheduler: freed %d idle Paddle layout pipeline(s) for %s", freed, target_model)
        if need_switch:
            self.unload_ollama_models(keep_model=target_model)
            logger.info("GPU scheduler: switched local LLM %s -> %s", prev, target_model)

    def acquire_translation(self, doc_id: str) -> None:
        """Track an active translation task so its model stays resident until completion."""
        with self._lock:
            self._translate_active.add(doc_id)

    def release_translation(self, doc_id: str, is_local: bool = True) -> bool:
        """Release the local translation model once no translation jobs remain active."""
        with self._lock:
            self._translate_active.discard(doc_id)
            idle_trans = len(self._translate_active) == 0
        if not is_local or not idle_trans:
            return False
        unloaded = self.unload_ollama_models()
        if unloaded:
            logger.info("GPU scheduler: released translation model after %s finished", doc_id)
        return unloaded


model_scheduler = GPUModelScheduler()
