from __future__ import annotations

import concurrent.futures
import json
import logging
import math
import re
import socket
import ssl
import threading
import time
import uuid
from typing import Any, Callable, Iterator
from urllib.parse import urlparse

import httpx

from app.core.config import settings
from app.core.database import db
from app.services.model_scheduler import model_scheduler

logger = logging.getLogger("lanocr.ai")

TRANSLATE_DOMAIN_CONSTRAINT = (
    "翻译的大多是古代的汉学文献。请特别注意识别文中的旧式中文音译和清末民初历史风物，"
    "务必还原为准确的中国历史专有名词、典籍名和地道中文表达，避免直译。"
)
TRANSLATE_SYSTEM_PROMPT = (
    "你是精通多语种（含德语、法语、英语、拉丁语及高棉语/柬埔寨语、泰语等东南亚小语种）"
    "与古代汉学文献、清末民初史料的资深文献翻译专家。"
    + TRANSLATE_DOMAIN_CONSTRAINT
)


def _strip_think_tags(text: str) -> str:
    return re.sub(r"<think>[\s\S]*?</think>", "", text or "", flags=re.IGNORECASE).strip()


class PaddleAIService:
    """
    Integrates PaddleOCR's PPDocTranslation pipeline (Translate_CommonText prompt engineering +
    layout-aware chunking) with the local LLM server (Ollama / OpenAI-compatible API), plus
    multi-level AI summarization (document / page / section) and grounded document Q&A.
    """

    def __init__(self) -> None:
        self._trans_lock = threading.Lock()
        self._pp_translator: Any = None
        self._local_models_cache: tuple[float, list[str]] = (0.0, [])
        self._last_used = time.monotonic()
        self._translate_pool = concurrent.futures.ThreadPoolExecutor(
            max_workers=max(6, settings.translate_workers * 2),
            thread_name_prefix="lanocr-trans",
        )
        # Dedicated executor for parallel page/section summaries alongside OCR & translation
        self._summary_pool = concurrent.futures.ThreadPoolExecutor(
            max_workers=4,
            thread_name_prefix="lanocr-sum",
        )
        # Dedicated coordinator pool for parallel per-page translation tasks
        self._page_trans_pool = concurrent.futures.ThreadPoolExecutor(
            max_workers=max(6, settings.translate_workers),
            thread_name_prefix="lanocr-pagetrans",
        )
        self._http_client = httpx.Client(
            timeout=httpx.Timeout(180.0, connect=10.0),
            limits=httpx.Limits(max_connections=48, max_keepalive_connections=24),
        )

    def touch(self) -> None:
        self._last_used = time.monotonic()

    @property
    def idle_seconds(self) -> float:
        return max(0.0, time.monotonic() - self._last_used)

    def _ollama_root(self) -> str:
        base = settings.llm_base_url.rstrip("/")
        return base[:-3] if base.endswith("/v1") else base

    def list_local_models(self, force_refresh: bool = False) -> list[str]:
        now = time.monotonic()
        if not force_refresh and (now - self._local_models_cache[0]) < 60.0:
            return self._local_models_cache[1]
        base = settings.llm_base_url.rstrip("/")
        try:
            with httpx.Client(timeout=3.0) as client:
                r = client.get(f"{base}/models")
                if r.status_code == 200:
                    models = [m.get("id", "") for m in r.json().get("data", []) if m.get("id")]
                    self._local_models_cache = (now, models)
                    return models
        except Exception:
            pass
        return self._local_models_cache[1]

    def resolve_runtime_llm(self, task_type: str = "general") -> dict[str, Any]:
        """Resolve active API profile (external ccswitch profile OR local Ollama models)."""
        active_id = db.get_setting("active_ai_profile_id", "local")
        if active_id and active_id != "local":
            prof = db.get_ai_profile_raw(active_id)
            if prof:
                return {
                    "profile_id": prof["id"],
                    "name": prof["name"],
                    "base_url": prof["base_url"].rstrip("/"),
                    "api_key": prof.get("api_key") or "EMPTY",
                    "model": prof["model_name"],
                    "is_local": False,
                    "label": f"{prof['name']} · {prof['model_name']}",
                }

        model = settings.llm_model
        if task_type == "translate":
            avail = self.list_local_models()
            pref = settings.local_translate_model.strip()
            if pref and any(m == pref or m.startswith(pref.split(":")[0]) for m in avail):
                # Prefer exact tag match first
                model = pref if pref in avail else next(m for m in avail if m.startswith(pref.split(":")[0]))
        return {
            "profile_id": "local",
            "name": "本地模型",
            "base_url": settings.llm_base_url.rstrip("/"),
            "api_key": settings.llm_api_key,
            "model": model,
            "is_local": True,
            "label": f"本地模型 · {model}",
        }

    def release_ollama_vram(self) -> bool:
        """Unload any loaded local Ollama models so GPU VRAM is freed immediately."""
        return model_scheduler.unload_ollama_models()

    def test_api_profile(self, base_url: str, api_key: str, model_name: str) -> dict[str, Any]:
        """Step-by-step network, TLS, auth, and live model probe with structured error diagnostics."""
        raw_url = (base_url or "").strip().rstrip("/")
        model = (model_name or "").strip()
        if not raw_url.startswith(("http://", "https://")):
            return {
                "ok": False,
                "status_code": 0,
                "latency_ms": 0,
                "stage": "URL 校验",
                "summary": "Base URL 格式无效",
                "diagnostic_detail": "Base URL 必须以 http:// 或 https:// 开头（例如 https://api.deepseek.com/v1）。",
                "available_models": [],
            }
        parsed = urlparse(raw_url)
        host = parsed.hostname or ""
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        if not host:
            return {
                "ok": False,
                "status_code": 0,
                "latency_ms": 0,
                "stage": "URL 校验",
                "summary": "缺少主机地址",
                "diagnostic_detail": f"无法从 {raw_url} 解析主机名。",
                "available_models": [],
            }

        t_start = time.perf_counter()
        # 1. DNS + TCP connectivity check
        try:
            socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            with socket.create_connection((host, port), timeout=5.0):
                pass
        except socket.gaierror as exc:
            return {
                "ok": False,
                "status_code": 0,
                "latency_ms": int((time.perf_counter() - t_start) * 1000),
                "stage": "DNS 解析",
                "summary": f"域名解析失败：{host}",
                "diagnostic_detail": f"服务器容器无法解析域名 {host}（{exc}），请检查网络或代理设置。",
                "available_models": [],
            }
        except Exception as exc:
            return {
                "ok": False,
                "status_code": 0,
                "latency_ms": int((time.perf_counter() - t_start) * 1000),
                "stage": "TCP 连接",
                "summary": f"无法连接到 {host}:{port}",
                "diagnostic_detail": f"端口不可达或连接超时（{exc}）。请确认服务已启动且允许容器内网络访问。",
                "available_models": [],
            }

        headers = {"Authorization": f"Bearer {api_key.strip() or 'EMPTY'}"}
        available_models: list[str] = []
        # 2. /models probe (best-effort)
        try:
            with httpx.Client(timeout=12.0) as client:
                mr = client.get(f"{raw_url}/models", headers=headers)
                if mr.status_code == 200:
                    data = mr.json()
                    available_models = [m.get("id", "") for m in data.get("data", []) if m.get("id")][:25]
        except Exception:
            pass

        # 3. Live /chat/completions probe
        if not model:
            model = available_models[0] if available_models else ""
        if not model:
            return {
                "ok": False,
                "status_code": 0,
                "latency_ms": int((time.perf_counter() - t_start) * 1000),
                "stage": "模型参数",
                "summary": "未指定模型名称",
                "diagnostic_detail": "请输入有效的 Model ID（如 deepseek-chat、gpt-4o-mini、qwen-plus）。",
                "available_models": available_models,
            }

        try:
            with httpx.Client(timeout=20.0) as client:
                resp = client.post(
                    f"{raw_url}/chat/completions",
                    headers=headers,
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": "Reply with OK"}],
                        "max_tokens": 16,
                        "temperature": 0,
                    },
                )
            latency_ms = int((time.perf_counter() - t_start) * 1000)
            if resp.status_code == 200:
                return {
                    "ok": True,
                    "status_code": 200,
                    "latency_ms": latency_ms,
                    "stage": "推理连通",
                    "summary": f"连通正常（{latency_ms} ms）",
                    "diagnostic_detail": f"模型 {model} 响应正常，可用于翻译、AI 摘要与全局 RAG 问答。",
                    "available_models": available_models,
                }

            body_preview = resp.text[:300]
            if resp.status_code in (401, 403):
                summary = f"鉴权失败 (HTTP {resp.status_code})"
                detail = f"API Key 无效、已过期或权限不足。响应：{body_preview}"
            elif resp.status_code == 404:
                summary = "接口路径或模型不存在 (HTTP 404)"
                detail = f"请检查 Base URL 是否需包含 /v1 后缀，及模型名 {model} 是否正确。响应：{body_preview}"
            elif resp.status_code == 429:
                summary = "额度受限或触发限流 (HTTP 429)"
                detail = f"账户余额不足或请求频率过高。响应：{body_preview}"
            else:
                summary = f"接口返回异常 (HTTP {resp.status_code})"
                detail = body_preview or "服务端返回非 200 状态码。"
            return {
                "ok": False,
                "status_code": resp.status_code,
                "latency_ms": latency_ms,
                "stage": "接口响应",
                "summary": summary,
                "diagnostic_detail": detail,
                "available_models": available_models,
            }
        except (httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
            return {
                "ok": False,
                "status_code": 0,
                "latency_ms": int((time.perf_counter() - t_start) * 1000),
                "stage": "请求超时",
                "summary": "模型响应超时",
                "diagnostic_detail": f"网络延迟过高或网关无响应（{exc}）。",
                "available_models": available_models,
            }
        except ssl.SSLError as exc:
            return {
                "ok": False,
                "status_code": 0,
                "latency_ms": int((time.perf_counter() - t_start) * 1000),
                "stage": "TLS/SSL 握手",
                "summary": "HTTPS 证书校验失败",
                "diagnostic_detail": f"TLS 握手异常（{exc}）。",
                "available_models": available_models,
            }
        except Exception as exc:
            return {
                "ok": False,
                "status_code": 0,
                "latency_ms": int((time.perf_counter() - t_start) * 1000),
                "stage": "网络请求",
                "summary": f"请求异常：{type(exc).__name__}",
                "diagnostic_detail": str(exc),
                "available_models": available_models,
            }

    def check_llm_health(self) -> tuple[bool, str]:
        runtime = self.resolve_runtime_llm("general")
        base = runtime["base_url"]
        try:
            with httpx.Client(timeout=3.0) as client:
                r = client.get(f"{base}/models", headers={"Authorization": f"Bearer {runtime['api_key']}"})
                if r.status_code == 200:
                    return True, runtime["model"]
        except Exception:
            pass
        return False, runtime["model"]

    @staticmethod
    def _is_ctx_overflow_error(exc: Exception) -> bool:
        if not isinstance(exc, httpx.HTTPStatusError) or exc.response.status_code != 400:
            return False
        body = (exc.response.text or "").lower()
        return "exceed_context_size" in body or "context" in body or "n_ctx" in body

    @staticmethod
    def _cap_messages_chars(messages: list[dict[str, str]], max_user_chars: int = 4400) -> list[dict[str, str]]:
        """Trim oversized user prompts safely while keeping trailing user questions intact."""
        capped: list[dict[str, str]] = []
        for msg in messages:
            m = dict(msg)
            content = m.get("content") or ""
            if m.get("role") == "user" and len(content) > max_user_chars:
                q_idx = content.rfind("\n\n用户问题：")
                if q_idx != -1 and len(content) - q_idx < max_user_chars // 2:
                    tail = content[q_idx:]
                    head_budget = max(400, max_user_chars - len(tail) - 32)
                    m["content"] = content[:head_budget] + "\n...[部分内容已精简以适配上下文]..." + tail
                else:
                    m["content"] = content[:max_user_chars] + "\n...[部分内容已精简以适配上下文]"
            capped.append(m)
        return capped

    def _chat_completion(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.15,
        max_tokens: int = 2048,
        task_type: str = "general",
    ) -> str:
        runtime = self.resolve_runtime_llm(task_type)
        if runtime["is_local"]:
            self.touch()
            model_scheduler.prepare_llm(runtime["model"], is_local=True)
        url = runtime["base_url"] + "/chat/completions"
        headers = {"Authorization": f"Bearer {runtime['api_key']}"}
        char_limit = 4400 if runtime["is_local"] else 16000
        work_msgs = self._cap_messages_chars(messages, max_user_chars=char_limit)

        for attempt in range(3):
            payload: dict[str, Any] = {
                "model": runtime["model"],
                "messages": work_msgs,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            resp = self._http_client.post(url, json=payload, headers=headers)
            try:
                resp.raise_for_status()
                raw = resp.json()["choices"][0]["message"]["content"]
                return _strip_think_tags(raw)
            except httpx.HTTPStatusError as exc:
                if self._is_ctx_overflow_error(exc) and attempt < 2:
                    cur_max = max((len(m.get("content") or "") for m in work_msgs if m.get("role") == "user"), default=3000)
                    next_limit = max(1200, int(cur_max * 0.55))
                    logger.warning(
                        "Context overflow (400) for model %s; retrying with %d chars (attempt %d)",
                        runtime["model"],
                        next_limit,
                        attempt + 1,
                    )
                    work_msgs = self._cap_messages_chars(work_msgs, max_user_chars=next_limit)
                    continue
                raise
        raise RuntimeError("模型上下文超限重试后仍失败")

    @staticmethod
    def _split_chunks(text: str, max_chars: int = 2600) -> list[str]:
        if len(text) <= max_chars:
            return [text]
        chunks: list[str] = []
        buf: list[str] = []
        cur = 0
        for para in text.split("\n"):
            if cur + len(para) + 1 > max_chars and buf:
                chunks.append("\n".join(buf))
                buf = [para]
                cur = len(para)
            else:
                buf.append(para)
                cur += len(para) + 1
        if buf:
            chunks.append("\n".join(buf))
        return chunks

    @staticmethod
    def _build_translate_messages(src_desc: str, body: str, batched: bool = False) -> list[dict[str, str]]:
        if batched:
            prompt = (
                f"请将下面以 `<<<B0>>>`、`<<<B1>>>` 等标记分段的多段{src_desc}文本，分别精准、忠实地翻译为自然流畅的简体中文。\n"
                f"领域要求：{TRANSLATE_DOMAIN_CONSTRAINT}\n"
                "格式要求：\n"
                "1. 必须严格保留每一段的起始标记行 `<<<B数字>>>`，顺序与原文完全一致；\n"
                "2. 保留数字、公式及 HTML/Markdown 表格标签；\n"
                "3. 只输出标记和对应的简体中文译文，不要附加任何解释或评论：\n\n"
                f"{body}"
            )
        else:
            prompt = (
                f"请将以下{src_desc}文本精准、忠实地翻译为自然流畅的简体中文。\n"
                f"领域要求：{TRANSLATE_DOMAIN_CONSTRAINT}\n"
                "格式要求：保留数字、公式及 HTML/Markdown 表格标签，只输出简体中文译文，不要附加任何解释或评论：\n\n"
                f"{body}"
            )
        return [
            {"role": "system", "content": TRANSLATE_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]

    def translate_text_to_zh(self, text: str, source_lang_name: str = "") -> str:
        clean = (text or "").strip()
        if not clean:
            return ""
        src_desc = source_lang_name or "原文语言"
        out_parts: list[str] = []
        for chunk in self._split_chunks(clean, max_chars=2600):
            messages = self._build_translate_messages(src_desc, chunk, batched=False)
            last_err: Exception | None = None
            translated = ""
            for attempt in range(2):
                try:
                    translated = self._chat_completion(
                        messages,
                        temperature=0.08,
                        max_tokens=2048,
                        task_type="translate",
                    )
                    if translated:
                        break
                except Exception as exc:
                    last_err = exc
                    if attempt == 0:
                        time.sleep(0.4)
            if not translated and last_err is not None:
                raise last_err
            out_parts.append(translated)
        return "\n".join(p for p in out_parts if p).strip()

    def _translate_batch_packed(self, items: list[dict[str, Any]]) -> dict[str, str]:
        """Translate a small batch of page blocks in one LLM call using explicit <<<Bi>>> markers."""
        if not items:
            return {}
        if len(items) == 1:
            it = items[0]
            zh = self.translate_text_to_zh(it["src"], it.get("lang", ""))
            return {it["id"]: zh} if zh else {}

        langs = [it.get("lang", "").strip() for it in items if it.get("lang", "").strip()]
        src_desc = langs[0] if langs else "原文语言"
        body = "\n\n".join(f"<<<B{i}>>>\n{it['src']}" for i, it in enumerate(items))
        raw = self._chat_completion(
            self._build_translate_messages(src_desc, body, batched=True),
            temperature=0.08,
            max_tokens=2048,
            task_type="translate",
        )
        matches = list(re.finditer(r"(?:<<<|<|\[)\s*B(\d+)\s*(?:>>>|>|\])", raw))
        parsed: dict[str, str] = {}
        for idx, m in enumerate(matches):
            blk_idx = int(m.group(1))
            if not (0 <= blk_idx < len(items)):
                continue
            end_pos = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw)
            seg = re.sub(r"(?:<<<|<|\[)\s*B\d+\s*(?:>>>|>|\])", "", raw[m.end() : end_pos]).strip()
            if seg:
                parsed[items[blk_idx]["id"]] = seg
        return parsed

    def translate_blocks_subset(
        self, page_id: str, blocks: list[dict[str, Any]], force: bool = False
    ) -> list[tuple[str, str]]:
        """Translate a single page's blocks using packed multi-block batches + concurrent fallback."""
        updates: list[tuple[str, str]] = []
        pending: list[dict[str, Any]] = []

        for b in blocks:
            src = (b.get("edited_content") or b.get("content") or "").strip()
            if not src:
                continue
            if not force and (b.get("translated_content") or "").strip():
                continue
            if not force and b.get("language_code") == "zh":
                updates.append((b["id"], src))
            else:
                pending.append({"id": b["id"], "src": src, "lang": b.get("language_name", "")})

        if pending:
            # Pack blocks on the same page up to <=2400 chars / <=10 blocks to minimize round-trips and repeated prompt overhead
            batches: list[list[dict[str, Any]]] = []
            cur_batch: list[dict[str, Any]] = []
            cur_chars = 0
            for item in pending:
                slen = len(item["src"])
                if cur_batch and (cur_chars + slen > 2400 or len(cur_batch) >= 10):
                    batches.append(cur_batch)
                    cur_batch = [item]
                    cur_chars = slen
                else:
                    cur_batch.append(item)
                    cur_chars += slen
            if cur_batch:
                batches.append(cur_batch)

            translated_map: dict[str, str] = {}
            if len(batches) == 1:
                try:
                    translated_map.update(self._translate_batch_packed(batches[0]))
                except Exception as exc:
                    logger.warning("Packed page batch translation failed: %s", exc)
            else:
                futs = [self._translate_pool.submit(self._translate_batch_packed, bt) for bt in batches]
                for fut in concurrent.futures.as_completed(futs):
                    try:
                        translated_map.update(fut.result())
                    except Exception as exc:
                        logger.warning("Packed batch translation error: %s", exc)

            # Concurrently fall back ONLY for any blocks missing from packed results
            missing = [item for item in pending if not translated_map.get(item["id"])]
            if missing:
                futures = {
                    self._translate_pool.submit(self.translate_text_to_zh, item["src"], item["lang"]): item["id"]
                    for item in missing
                }
                for fut in concurrent.futures.as_completed(futures):
                    bid = futures[fut]
                    try:
                        zh = fut.result()
                    except Exception as exc:
                        logger.warning("Block %s translation failed: %s", bid, exc)
                        zh = ""
                    if zh:
                        translated_map[bid] = zh

            for item in pending:
                zh = translated_map.get(item["id"], "")
                if zh:
                    updates.append((item["id"], zh))

        if pending and not updates:
            raise RuntimeError("本页译文生成均未返回内容，请检查翻译模型服务连通性")

        if updates:
            db.update_block_translations(updates)
            zh_map = dict(updates)
            md_parts = [
                (zh_map.get(b["id"]) or b.get("translated_content") or b.get("edited_content") or b.get("content") or "").strip()
                for b in blocks
            ]
            db.update_page_translated_markdown(page_id, "\n\n".join(x for x in md_parts if x))

        return updates

    def translate_document(
        self,
        doc_id: str,
        force: bool = False,
        progress_cb: Callable[[int, int, float], None] | None = None,
        should_pause: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        doc = db.get_document(doc_id)
        if not doc:
            raise ValueError("文档不存在")

        pages = db.get_document_pages_with_blocks(doc_id)
        if not pages:
            return doc

        total_pages = len(pages)
        pending_pages: list[dict[str, Any]] = []
        done_count = 0
        for p in sorted(pages, key=lambda x: x["page_index"]):
            blocks = p.get("blocks", [])
            has_pending = any(
                (b.get("edited_content") or b.get("content") or "").strip()
                and (force or not (b.get("translated_content") or "").strip())
                for b in blocks
            )
            if has_pending:
                pending_pages.append(p)
            else:
                done_count += 1

        init_pct = round((done_count / max(1, total_pages)) * 100.0, 1)
        db.update_document(
            doc_id,
            translation_status="translating",
            translated_pages=done_count,
            translation_progress=init_pct,
        )
        if progress_cb:
            progress_cb(done_count, total_pages, init_pct)

        runtime = self.resolve_runtime_llm("translate")
        model_scheduler.acquire_translation(doc_id)
        paused_mid = False
        try:
            if pending_pages:
                with model_scheduler.llm_phase(runtime["model"], is_local=runtime["is_local"]):
                    max_workers = 12 if not runtime["is_local"] else min(4, max(2, settings.translate_workers))
                    workers = max(1, min(len(pending_pages), max_workers))
                    prog_lock = threading.Lock()
                    failed_pages = 0

                    with concurrent.futures.ThreadPoolExecutor(
                        max_workers=workers,
                        thread_name_prefix="lanocr-doctrans",
                    ) as pool:
                        # Dispatch in small sliding windows so pauses stop promptly without canceling 100+ queued blocks
                        window = workers * 2
                        for start in range(0, len(pending_pages), window):
                            if should_pause and should_pause():
                                paused_mid = True
                                break
                            batch_pages = pending_pages[start : start + window]
                            futures = [
                                pool.submit(self.translate_blocks_subset, p["id"], p.get("blocks", []), force)
                                for p in batch_pages
                            ]
                            for fut in concurrent.futures.as_completed(futures):
                                page_ok = True
                                try:
                                    fut.result()
                                except Exception as exc:
                                    page_ok = False
                                    failed_pages += 1
                                    logger.warning("Parallel page translation error in %s: %s", doc_id, exc)
                                if page_ok:
                                    with prog_lock:
                                        done_count += 1
                                        pct = round((done_count / max(1, total_pages)) * 100.0, 1)
                                        db.update_document(
                                            doc_id,
                                            translated_pages=done_count,
                                            translation_progress=pct,
                                        )
                                    if progress_cb:
                                        progress_cb(done_count, total_pages, pct)

                    if paused_mid:
                        pct = round((done_count / max(1, total_pages)) * 100.0, 1)
                        updated_doc = db.update_document(
                            doc_id,
                            translation_status="paused",
                            translated_pages=done_count,
                            translation_progress=pct,
                        )
                        assert updated_doc is not None
                        return updated_doc

                    if failed_pages >= len(pending_pages):
                        raise RuntimeError("全部待译页面均翻译失败，请检查模型服务或 API 配置")

            updated_doc = db.update_document(
                doc_id,
                translation_status="completed",
                translated_pages=total_pages,
                translation_progress=100.0,
            )
            assert updated_doc is not None
            return updated_doc
        except Exception as exc:
            logger.exception("Document translation failed for %s: %s", doc_id, exc)
            db.update_document(doc_id, translation_status="failed")
            raise
        finally:
            model_scheduler.release_translation(doc_id, is_local=runtime["is_local"])

    # --- AI Multi-Level Summarization ---
    def _build_page_summary_text(self, page_index: int, blocks: list[dict[str, Any]]) -> str:
        """Generate an objective single-page summary with honest fallback for non-text/minimal pages."""
        txt = self._page_text_for_ai({"page_index": page_index, "blocks": blocks})[:2400]
        if len(txt.strip()) < 12:
            has_media = any(b.get("block_label") in ("figure", "chart", "seal", "table") for b in blocks)
            return (
                "本页主要包含图像、图表或版面结构元素，未检出足够连续正文。"
                if has_media
                else "本页内容较少，未检出足够连续正文。"
            )
        for attempt in range(2):
            try:
                res = self._chat_completion(
                    [
                        {
                            "role": "system",
                            "content": "请用简体中文客观精炼地概括当前页核心内容（60-160字），切勿臆测或补充原文不存在的内容。",
                        },
                        {"role": "user", "content": f"第 {page_index + 1} 页内容：\n{txt}"},
                    ],
                    temperature=0.15,
                    max_tokens=450,
                )
                if res.strip():
                    return res.strip()
            except Exception as exc:
                logger.warning("Page %d summary attempt %d failed: %s", page_index, attempt + 1, exc)
                if attempt == 0:
                    time.sleep(0.3)
        return "本页正文已提取完毕（可点击查看原文与译文），摘要生成暂未完成。"

    def summarize_single_page(
        self, doc_id: str, page_index: int, blocks: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Summarize a single page from its blocks and upsert immediately into SQLite."""
        content = self._build_page_summary_text(page_index, blocks)
        title = f"第 {page_index + 1} 页摘要"
        db.upsert_summary(doc_id, "page", str(page_index), title, content)
        return {
            "id": str(uuid.uuid4()),
            "ref_key": str(page_index),
            "title": title,
            "content": content,
        }

    def generate_summaries(
        self,
        doc_id: str,
        scope: str = "document",
        force: bool = False,
        should_pause: Callable[[], bool] | None = None,
    ) -> list[dict[str, Any]]:
        doc = db.get_document(doc_id)
        if not doc:
            raise ValueError("文档不存在")
        pages = db.get_document_pages_with_blocks(doc_id)
        if not pages:
            return []

        pages_sorted = sorted(pages, key=lambda p: p["page_index"])
        if not force:
            cached = db.list_summaries(doc_id, scope)
            if scope != "page" and cached:
                return cached
            if scope == "page" and cached:
                existing_refs = {str(c["ref_key"]) for c in cached}
                missing_pages = [p for p in pages_sorted if str(p["page_index"]) not in existing_refs]
                if not missing_pages:
                    return db.list_summaries(doc_id, "page")
            else:
                missing_pages = pages_sorted
        else:
            missing_pages = pages_sorted

        runtime = self.resolve_runtime_llm("general")
        with model_scheduler.llm_phase(runtime["model"], is_local=runtime["is_local"]):
            if scope == "page":
                if force:
                    db.replace_summaries(doc_id, "page", [])
                for p in missing_pages:
                    if should_pause and should_pause():
                        break
                    try:
                        self.summarize_single_page(doc_id, p["page_index"], p.get("blocks", []))
                    except Exception as exc:
                        logger.warning("Sequential page %d summary failed: %s", p["page_index"], exc)
                return db.list_summaries(doc_id, "page")

        items: list[dict[str, Any]] = []
        if scope == "document":
            page_sums = db.list_summaries(doc_id, "page")
            snippets: list[str] = []
            if len(page_sums) >= max(1, len(pages_sorted) // 2):
                step = max(1, len(page_sums) // 20)
                sampled_sums = page_sums[::step][:20]
                for s in sampled_sums:
                    pnum = int(s["ref_key"]) + 1 if str(s.get("ref_key", "")).isdigit() else 1
                    snippets.append(f"【第 {pnum} 页摘要】\n{(s.get('content') or '')[:220]}")
            else:
                step = max(1, len(pages_sorted) // 16)
                sampled_pages = pages_sorted[::step][:16]
                for p in sampled_pages:
                    page_txt = self._page_text_for_ai(p)[:280]
                    if page_txt:
                        snippets.append(f"【第 {p['page_index'] + 1} 页】\n{page_txt}")
            joined = "\n\n".join(snippets)[:4200]
            prompt = (
                f"请用简体中文对文档《{doc['filename']}》进行系统性总结，按以下结构输出：\n"
                "1. 核心主旨（2-3句话）\n"
                "2. 关键要点（分条列出3-6条）\n"
                "3. 涉及语种、人物或机构实体\n\n"
                f"文档内容：\n{joined}"
            )
            summary_text = self._chat_completion(
                [
                    {"role": "system", "content": "你是专业多语种文献研究助理，输出客观严谨的中文总结。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
                max_tokens=900,
            )
            items.append(
                {
                    "id": str(uuid.uuid4()),
                    "ref_key": "document",
                    "title": f"全文总结 · {doc['filename']}",
                    "content": summary_text,
                }
            )
        elif scope == "section":
            sections = self._group_pages_into_sections(pages_sorted)
            for sec in sections:
                content = self._chat_completion(
                    [
                        {"role": "system", "content": "请用简体中文总结该章节的核心情节或要点（120-250字）。"},
                        {"role": "user", "content": f"章节《{sec['title']}》内容：\n{sec['text'][:2800]}"},
                    ],
                    temperature=0.2,
                    max_tokens=500,
                )
                items.append(
                    {
                        "id": str(uuid.uuid4()),
                        "ref_key": sec["ref_key"],
                        "title": f"{sec['title']}（第 {sec['start_page'] + 1} 页起）",
                        "content": content,
                    }
                )

        return db.replace_summaries(doc_id, scope, items)

    @staticmethod
    def _page_text_for_ai(page: dict[str, Any]) -> str:
        parts: list[str] = []
        for b in page.get("blocks", []):
            zh = (b.get("translated_content") or "").strip()
            orig = (b.get("edited_content") or b.get("content") or "").strip()
            if zh and orig and zh != orig:
                parts.append(f"{zh}\n（原文：{orig[:260]}）")
            elif orig:
                parts.append(orig)
        return "\n".join(parts)

    @staticmethod
    def _group_pages_into_sections(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        sections: list[dict[str, Any]] = []
        current: dict[str, Any] = {"title": "开篇导言", "start_page": 0, "ref_key": "0", "chunks": []}

        for p in pages:
            for b in p.get("blocks", []):
                lbl = b.get("block_label", "text")
                txt = (b.get("translated_content") or b.get("edited_content") or b.get("content") or "").strip()
                if not txt:
                    continue
                if lbl in ("doc_title", "section_title") and len(txt) <= 90:
                    if current["chunks"]:
                        sections.append(
                            {
                                "title": current["title"],
                                "start_page": current["start_page"],
                                "ref_key": current["ref_key"],
                                "text": "\n".join(current["chunks"]),
                            }
                        )
                    current = {
                        "title": txt,
                        "start_page": p["page_index"],
                        "ref_key": str(p["page_index"]),
                        "chunks": [],
                    }
                else:
                    current["chunks"].append(txt)

        if current["chunks"]:
            sections.append(
                {
                    "title": current["title"],
                    "start_page": current["start_page"],
                    "ref_key": current["ref_key"],
                    "text": "\n".join(current["chunks"]),
                }
            )
        if not sections and pages:
            # Chunk every 5 pages as logical sections if no explicit headings detected
            for start in range(0, len(pages), 5):
                chunk_pages = pages[start : start + 5]
                txt = "\n".join(
                    PaddleAIService._page_text_for_ai(cp) for cp in chunk_pages
                )
                sections.append(
                    {
                        "title": f"第 {start + 1}–{start + len(chunk_pages)} 页部分",
                        "start_page": start,
                        "ref_key": str(start),
                        "text": txt,
                    }
                )
        return sections

    # --- Grounded Document Q&A ---
    def _prepare_chat_context(
        self, doc_id: str, question: str
    ) -> tuple[dict[str, Any], str, list[dict[str, Any]], list[dict[str, str]]]:
        doc = db.get_document(doc_id)
        if not doc:
            raise ValueError("文档不存在")

        q = question.strip()
        if not q:
            raise ValueError("请输入问题")

        db.add_chat_message(str(uuid.uuid4()), doc_id, "user", q, [])

        pages = db.get_document_pages_with_blocks(doc_id)
        tokens = [t.lower() for t in re.findall(r"[\u4e00-\u9fff]+|[a-zA-Z0-9\u1780-\u17ff]{2,}", q)]
        bigrams: list[str] = []
        for t in tokens:
            if re.match(r"^[\u4e00-\u9fff]{3,}$", t):
                bigrams.extend(t[i : i + 2] for i in range(len(t) - 1))
        search_terms = list(dict.fromkeys(tokens + bigrams))

        scored: list[tuple[int, dict[str, Any]]] = []
        for p in pages:
            for b in p.get("blocks", []):
                orig = (b.get("edited_content") or b.get("content") or "").strip()
                zh = (b.get("translated_content") or "").strip()
                hay = f"{orig}\n{zh}".lower()
                if not hay.strip():
                    continue
                score = sum(hay.count(term) for term in search_terms)
                scored.append((score, {"page_index": p["page_index"], "orig": orig, "zh": zh, "block_id": b["id"]}))

        scored.sort(key=lambda x: x[0], reverse=True)
        top_hits = [item for sc, item in scored[:8] if sc > 0]
        if len(top_hits) < 4:
            existing_ids = {h["block_id"] for h in top_hits}
            for _, item in scored:
                if item["block_id"] not in existing_ids:
                    top_hits.append(item)
                if len(top_hits) >= 6:
                    break

        context_lines: list[str] = []
        citations: list[dict[str, Any]] = []
        seen_pages: set[int] = set()
        for h in top_hits:
            pnum = h["page_index"] + 1
            body = h["zh"] or h["orig"]
            if h["zh"] and h["orig"] and h["zh"] != h["orig"]:
                body = f"{h['zh']}（原文：{h['orig'][:220]}）"
            context_lines.append(f"[第 {pnum} 页] {body[:700]}")
            if h["page_index"] not in seen_pages:
                seen_pages.add(h["page_index"])
                citations.append(
                    {
                        "page_index": h["page_index"],
                        "page_number": pnum,
                        "block_id": h["block_id"],
                        "excerpt": (h["zh"] or h["orig"])[:120],
                    }
                )

        summaries = db.list_summaries(doc_id, "document")
        summary_ctx = f"\n文档全局摘要：\n{summaries[0]['content']}\n" if summaries else ""

        prompt = (
            f"请严格基于以下文档《{doc['filename']}》的检索片段回答用户问题。"
            "回答中请标注引用页码（例如 [第 3 页]），若文档未提及请如实说明。\n"
            f"{summary_ctx}\n相关文档片段：\n" + "\n\n".join(context_lines) + f"\n\n用户问题：{q}"
        )
        messages = [
            {"role": "system", "content": "你是严谨的多语种文档智能问答助手，仅依据文档内容用简体中文作答。"},
            {"role": "user", "content": prompt},
        ]
        return doc, q, citations, messages

    def chat_with_document(self, doc_id: str, question: str) -> dict[str, Any]:
        _, _, citations, messages = self._prepare_chat_context(doc_id, question)
        answer = self._chat_completion(messages, temperature=0.2, max_tokens=1500)
        return db.add_chat_message(str(uuid.uuid4()), doc_id, "assistant", answer, citations)

    def _stream_sse_chat(
        self,
        messages: list[dict[str, str]],
        citations: list[dict[str, Any]],
        on_save: Callable[[str, str], dict[str, Any]],
        max_tokens: int | None = None,
        temperature: float = 0.2,
        char_limit_override: int | None = None,
        rag_trace: dict[str, Any] | None = None,
    ) -> Iterator[str]:
        """Shared OpenAI-compatible SSE token streamer used by both per-doc chat and global RAG."""
        if rag_trace is not None:
            yield f"data: {json.dumps({'type': 'rag_trace', 'trace': rag_trace}, ensure_ascii=False)}\n\n"
        yield f"data: {json.dumps({'type': 'citations', 'citations': citations}, ensure_ascii=False)}\n\n"

        runtime = self.resolve_runtime_llm("general")
        if runtime["is_local"]:
            self.touch()
        url = runtime["base_url"] + "/chat/completions"
        headers = {"Authorization": f"Bearer {runtime['api_key']}"}
        out_tokens = int(max_tokens or (2400 if runtime["is_local"] else 4096))
        if runtime["is_local"]:
            out_tokens = max(512, min(out_tokens, 4096))
        else:
            out_tokens = max(512, min(out_tokens, 16384))
        default_limit = 11000 if runtime["is_local"] else 32000
        char_limit = int(char_limit_override or default_limit)
        work_msgs = self._cap_messages_chars(messages, max_user_chars=char_limit)

        chunks: list[str] = []
        in_think = False
        pending_buf = ""

        try:
            with model_scheduler.llm_phase(runtime["model"], is_local=runtime["is_local"], urgent=True):
                with httpx.Client(timeout=180.0) as client:
                    for attempt in range(2):
                        payload = {
                            "model": runtime["model"],
                            "messages": work_msgs,
                            "temperature": float(temperature),
                            "max_tokens": out_tokens,
                            "stream": True,
                        }
                        with client.stream("POST", url, json=payload, headers=headers) as resp:
                            if resp.status_code == 400 and attempt == 0:
                                err_body = resp.read().decode("utf-8", errors="ignore").lower()
                                if "context" in err_body or "n_ctx" in err_body or "exceed_context_size" in err_body:
                                    cur_max = max(
                                        (len(m.get("content") or "") for m in work_msgs if m.get("role") == "user"),
                                        default=3000,
                                    )
                                    work_msgs = self._cap_messages_chars(work_msgs, max_user_chars=max(1200, int(cur_max * 0.55)))
                                    continue
                            resp.raise_for_status()
                            for raw_line in resp.iter_lines():
                                if not raw_line:
                                    continue
                                line = raw_line[5:].strip() if raw_line.startswith("data:") else raw_line.strip()
                                if not line or line == "[DONE]":
                                    continue
                                try:
                                    data = json.loads(line)
                                except json.JSONDecodeError:
                                    continue
                                delta = (data.get("choices") or [{}])[0].get("delta", {}).get("content") or ""
                                if not delta:
                                    continue

                                pending_buf += delta
                                emit_parts: list[str] = []
                                while pending_buf:
                                    if in_think:
                                        end_idx = pending_buf.lower().find("</think>")
                                        if end_idx == -1:
                                            if len(pending_buf) > 16:
                                                pending_buf = pending_buf[-16:]
                                            break
                                        pending_buf = pending_buf[end_idx + 8 :]
                                        in_think = False
                                    else:
                                        start_idx = pending_buf.lower().find("<think>")
                                        if start_idx == -1:
                                            emit_parts.append(pending_buf)
                                            pending_buf = ""
                                        else:
                                            if start_idx > 0:
                                                emit_parts.append(pending_buf[:start_idx])
                                            pending_buf = pending_buf[start_idx + 7 :]
                                            in_think = True

                                emit_txt = "".join(emit_parts)
                                if emit_txt:
                                    chunks.append(emit_txt)
                                    yield f"data: {json.dumps({'type': 'delta', 'content': emit_txt}, ensure_ascii=False)}\n\n"
                            break
        except Exception as exc:
            lbl = runtime["label"]
            logger.exception("Streaming chat failed (%s): %s", lbl, exc)
            if not chunks:
                err_msg = f"调用 {lbl} 失败：{exc}"
                yield f"data: {json.dumps({'type': 'error', 'message': err_msg}, ensure_ascii=False)}\n\n"
                return

        full_answer = _strip_think_tags("".join(chunks)).strip() or "未能生成有效回复，请重试。"
        saved_msg = on_save(full_answer, runtime["label"])
        yield f"data: {json.dumps({'type': 'done', 'message': saved_msg}, ensure_ascii=False)}\n\n"

    def stream_chat_with_document(self, doc_id: str, question: str) -> Iterator[str]:
        """Yield SSE chunks (`citations`, `delta`, `done`, `error`) while streaming LLM tokens."""
        try:
            _, _, citations, messages = self._prepare_chat_context(doc_id, question)
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': str(exc)}, ensure_ascii=False)}\n\n"
            return

        yield from self._stream_sse_chat(
            messages,
            citations,
            lambda ans, _lbl: db.add_chat_message(str(uuid.uuid4()), doc_id, "assistant", ans, citations),
        )

    @staticmethod
    def _tokenize_multilingual(text: str) -> tuple[list[str], list[str], list[str]]:
        """Extract strong multilingual terms, CJK n-grams, and non-stop single CJK chars."""
        raw_tokens = [
            t.lower()
            for t in re.findall(
                r"[\u4e00-\u9fff]+|[\u0400-\u04ff]{2,}|[\u1780-\u17ff]{2,}|[a-zA-ZÀ-ÖØ-öø-ÿ0-9]{2,}",
                text or "",
            )
        ]
        stop_cjk = set("的了是在有和与及或中里上下面些个这那什么哪些谁怎么如何请问能可以依据文档内容出现描写描述总结对比分析")
        strong: list[str] = []
        bigrams: list[str] = []
        cjk_chars: list[str] = []
        for t in raw_tokens:
            if re.match(r"^[\u4e00-\u9fff]+$", t):
                cleaned_parts = [p for p in re.split(f"[{''.join(stop_cjk)}]+", t) if p]
                for p in cleaned_parts:
                    if len(p) >= 2:
                        strong.append(p)
                    if len(p) >= 3:
                        bigrams.extend(p[i : i + 2] for i in range(len(p) - 1))
                    for ch in p:
                        cjk_chars.append(ch)
            else:
                strong.append(t)
        return (
            list(dict.fromkeys(strong)),
            list(dict.fromkeys(bigrams)),
            list(dict.fromkeys(cjk_chars)),
        )

    def _expand_cross_lingual_query(self, question: str) -> dict[str, list[str]]:
        """Expand a query into Chinese synonyms + English/Russian/German/French retrieval keywords."""
        prompt = (
            "你是跨语种文献检索词扩展专家。针对用户关于多语种馆藏文献（含中文、英文、俄语、德语、法语、高棉语等）的提问，"
            "请提取核心检索概念，并给出最有助于全文检索的跨语种关键词。\n"
            "严格只输出一行合法 JSON（不要 markdown 代码块），格式如下：\n"
            '{"zh":["词1","词2"],"en":["word1","word2"],"ru":["слово1"],"de":["wort1"],"fr":["mot1"]}\n'
            "要求：\n"
            "1. 每个语种列出 4~10 个最精准的具体名词、实体、同义词或下位具体词汇（例如问'自然现象'应包含风云雨雪雷电雾霾日月星辰洪水等对应各国词汇）；\n"
            "2. 词汇简洁，勿含空泛停用词。\n\n"
            f"用户问题：{question}"
        )
        try:
            raw = self._chat_completion(
                [
                    {"role": "system", "content": "只输出严格合法的单行 JSON 跨语种检索词词典。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=320,
                task_type="general",
            )
            m = re.search(r"\{[\s\S]*\}", raw)
            if m:
                data = json.loads(m.group(0))
                if isinstance(data, dict):
                    out: dict[str, list[str]] = {}
                    for lang in ("zh", "en", "ru", "de", "fr", "km"):
                        vals = data.get(lang)
                        if isinstance(vals, list):
                            cleaned = [str(v).strip().lower() for v in vals if str(v).strip() and len(str(v).strip()) >= 1]
                            if cleaned:
                                out[lang] = list(dict.fromkeys(cleaned[:12]))
                    return out
        except Exception as exc:
            logger.debug("Cross-lingual query expansion skipped: %s", exc)
        return {}

    def stream_global_rag(
        self,
        question: str,
        scope_mode: str = "all",
        document_ids: list[str] | None = None,
        rag_overrides: dict[str, Any] | None = None,
    ) -> Iterator[str]:
        """Cross-lingual multi-document BM25+IDF RAG retrieval + transparent evidence & SSE streaming."""
        q = (question or "").strip()
        if not q:
            yield f"data: {json.dumps({'type': 'error', 'message': '请输入检索或提问内容'}, ensure_ascii=False)}\n\n"
            return

        t_start = time.perf_counter()
        cfg = db.get_rag_settings()
        if rag_overrides:
            for k, v in rag_overrides.items():
                if v is not None and k in cfg:
                    cfg[k] = v

        top_k = max(4, min(60, int(cfg.get("top_k", 24))))
        max_per_doc = max(1, min(12, int(cfg.get("max_per_doc", 3))))
        min_sim = max(0.0, min(0.95, float(cfg.get("min_similarity", 0.08))))
        max_tokens = max(512, min(16384, int(cfg.get("max_tokens", 3072))))
        temperature = max(0.0, min(1.5, float(cfg.get("temperature", 0.25))))
        detail_level = str(cfg.get("detail_level", "comprehensive"))
        cross_lingual_expand = bool(cfg.get("cross_lingual_expand", True))
        include_bilingual = bool(cfg.get("include_bilingual_evidence", True))
        show_process = bool(cfg.get("show_evidence_process", True))

        target_ids = document_ids if (scope_mode in ("selected", "current") and document_ids) else None
        docs, blocks = db.query_rag_corpus(target_ids)
        if not docs:
            yield f"data: {json.dumps({'type': 'error', 'message': '所选范围内暂无已解析文档，请先上传或调整筛选范围'}, ensure_ascii=False)}\n\n"
            return

        doc_map = {d["id"]: d for d in docs}
        resolved_ids = [d["id"] for d in docs]
        db.add_rag_message(str(uuid.uuid4()), "user", q, scope_mode, resolved_ids, [], "")

        from app.services.language_detector import get_language_meta

        # Step 1: Multilingual tokenization + optional cross-lingual LLM query expansion
        base_strong, base_bigrams, base_chars = self._tokenize_multilingual(q)
        cross_map: dict[str, list[str]] = {}
        if cross_lingual_expand:
            cross_map = self._expand_cross_lingual_query(q)

        # Build weighted term table: (term, weight, is_core)
        weighted_terms: dict[str, tuple[float, bool]] = {}
        for t in base_strong:
            weighted_terms[t] = (3.2, True)
        for t in base_bigrams:
            weighted_terms.setdefault(t, (1.8, True))
        for terms_list in cross_map.values():
            for t in terms_list:
                if len(t) >= 2:
                    weighted_terms.setdefault(t, (2.2, False))
                elif re.match(r"^[\u4e00-\u9fff]$", t):
                    weighted_terms.setdefault(t, (0.9, False))
        for ch in base_chars:
            weighted_terms.setdefault(ch, (0.6, False))

        # Precompute rich doc metadata
        doc_meta_text: dict[str, str] = {}
        doc_lang_label: dict[str, str] = {}
        for d in docs:
            pcode = d.get("primary_language") or ""
            lang_label = get_language_meta(pcode)[0] if pcode else ""
            doc_lang_label[d["id"]] = lang_label
            meta_s = " / ".join(
                x for x in [d.get("filename", ""), lang_label, d.get("country", ""), d.get("category", ""), d.get("notes", "")] if x
            )
            doc_meta_text[d["id"]] = meta_s.lower()

        # Step 2: Prepare searchable entries & compute corpus-wide IDF
        entries: list[dict[str, Any]] = []
        for b in blocks:
            orig = (b.get("edited_content") or b.get("content") or "").strip()
            zh = (b.get("translated_content") or "").strip()
            if not orig and not zh:
                continue
            d_meta = doc_map.get(b["document_id"], {})
            hay = f"{doc_meta_text.get(b['document_id'], '')}\n{orig}\n{zh}".lower()
            entries.append(
                {
                    "document_id": b["document_id"],
                    "filename": d_meta.get("filename", ""),
                    "page_index": b["page_index"],
                    "block_id": b["id"],
                    "language_name": b.get("language_name") or doc_lang_label.get(b["document_id"], "") or "未知语种",
                    "orig": orig,
                    "zh": zh,
                    "hay": hay,
                    "meta_hay": doc_meta_text.get(b["document_id"], ""),
                    "len": max(40, len(orig) + len(zh)),
                }
            )

        num_blocks = max(1, len(entries))
        term_list = list(weighted_terms.items())
        df_map: dict[str, int] = {term: 0 for term, _ in term_list}
        for ent in entries:
            h = ent["hay"]
            for term, _ in term_list:
                if term in h:
                    df_map[term] += 1

        idf_map: dict[str, float] = {
            term: math.log((num_blocks + 1.0) / (df_map[term] + 1.0)) + 1.0
            for term, _ in term_list
        }
        avg_len = sum(e["len"] for e in entries) / num_blocks if entries else 300.0

        # Step 3: BM25-like scoring + normalized similarity percentage
        scored: list[tuple[float, float, list[str], dict[str, Any]]] = []
        max_possible_weight = max(1.0, sum(w * min(3.5, idf_map[t]) for t, (w, _) in term_list[:14]))
        for ent in entries:
            h = ent["hay"]
            m_hay = ent["meta_hay"]
            dl_norm = 0.75 + 0.25 * min(2.5, ent["len"] / max(60.0, avg_len))
            raw_score = 0.0
            matched: list[tuple[float, str]] = []
            for term, (base_w, _is_core) in term_list:
                cnt = h.count(term)
                if cnt <= 0:
                    continue
                tf = min(3.0, float(cnt))
                term_contrib = (base_w * idf_map[term] * tf) / dl_norm
                if term in m_hay:
                    term_contrib += 1.4 * idf_map[term]
                raw_score += term_contrib
                matched.append((term_contrib, term))
            if raw_score <= 0:
                continue
            matched.sort(key=lambda x: x[0], reverse=True)
            matched_terms = [t for _, t in matched[:8]]
            cov_ratio = min(1.0, len(matched) / max(1.0, min(6.0, len(term_list) * 0.45)))
            bm25_sat = 1.0 - math.exp(-raw_score / max(6.0, max_possible_weight * 0.48))
            similarity = min(0.99, max(0.05, round(0.45 * cov_ratio + 0.55 * bm25_sat, 3)))
            scored.append((raw_score, similarity, matched_terms, ent))

        scored.sort(key=lambda x: x[0], reverse=True)
        filtered = [row for row in scored if row[1] >= min_sim]
        if not filtered and scored:
            filtered = scored[: min(6, top_k)]

        picked: list[dict[str, Any]] = []
        per_doc_cnt: dict[str, int] = {}
        seen_block_text: set[str] = set()
        for raw_sc, sim, m_terms, ent in filtered:
            did = ent["document_id"]
            if per_doc_cnt.get(did, 0) >= max_per_doc:
                continue
            dedup_sig = (ent["zh"] or ent["orig"])[:80]
            if dedup_sig in seen_block_text:
                continue
            seen_block_text.add(dedup_sig)
            picked.append({**ent, "raw_score": round(raw_sc, 2), "similarity": sim, "matched_terms": m_terms})
            per_doc_cnt[did] = per_doc_cnt.get(did, 0) + 1
            if len(picked) >= top_k:
                break

        if not picked and entries:
            seen_d: set[str] = set()
            for ent in entries:
                did = ent["document_id"]
                if did in seen_d:
                    continue
                seen_d.add(did)
                picked.append({**ent, "raw_score": 0.0, "similarity": 0.15, "matched_terms": []})
                if len(picked) >= min(top_k, 12):
                    break

        retrieval_ms = round((time.perf_counter() - t_start) * 1000)

        # Build structured evidence snippets & rich citations
        context_lines: list[str] = []
        citations: list[dict[str, Any]] = []
        matched_doc_ids = list(dict.fromkeys(item["document_id"] for item in picked))
        matched_summaries: list[str] = []
        for did in matched_doc_ids[:10]:
            d_obj = doc_map.get(did, {})
            dsum = (d_obj.get("doc_summary") or "").strip()
            if dsum:
                matched_summaries.append(f"- 《{d_obj.get('filename', '')}》摘要：{dsum[:260]}")

        for rank, item in enumerate(picked, 1):
            pnum = item["page_index"] + 1
            sim_pct = int(round(item["similarity"] * 100))
            zh_txt = item["zh"]
            orig_txt = item["orig"]
            if include_bilingual and zh_txt and orig_txt and zh_txt != orig_txt:
                body = f"中文译文：{zh_txt[:520]}\n原语种文本（{item['language_name']}）：{orig_txt[:340]}"
            else:
                body = (zh_txt or orig_txt)[:720]
            terms_str = "、".join(item["matched_terms"][:5]) if item["matched_terms"] else "语境相关"
            context_lines.append(
                f"[依据#{rank} | 相似度 {sim_pct}% | 命中词：{terms_str}] 《{item['filename']}》 第 {pnum} 页：\n{body}"
            )
            citations.append(
                {
                    "rank": rank,
                    "document_id": item["document_id"],
                    "filename": item["filename"],
                    "page_index": item["page_index"],
                    "page_number": pnum,
                    "block_id": item["block_id"],
                    "similarity": sim_pct,
                    "score": item["raw_score"],
                    "language_name": item["language_name"],
                    "matched_terms": item["matched_terms"],
                    "zh_excerpt": (zh_txt or "")[:300],
                    "orig_excerpt": (orig_txt or "")[:300],
                    "excerpt": (zh_txt or orig_txt)[:160],
                }
            )

        doc_catalog_lines: list[str] = []
        for d in docs[:40]:
            lang_lbl = doc_lang_label.get(d["id"], "")
            meta_tag = " / ".join(x for x in [lang_lbl, d.get("country", "")] if x)
            doc_catalog_lines.append(f"《{d['filename']}》({meta_tag or '未知'}, {d.get('page_count', 0)}页)")

        detail_instruction = {
            "comprehensive": (
                "请进行**全面、详尽、条理清晰**的深度回答：\n"
                "1. 先给出总体综述与覆盖文献概况；\n"
                "2. 按核心维度/主题或具体类别分条展开，**尽量覆盖全部命中文献与证据片段**（不要只挑一两篇敷衍了事，也不要无故忽略相关片段）；\n"
                "3. 结合原语种与中文译文核对语义，严格区分“直接描写/实指”与“间接语境提及”；\n"
                "4. 每条结论与细节必须明确标注依据来源 `[#编号 · 《文件名》 第 N 页]`；\n"
                "5. 内容务必丰富翔实、逻辑严谨，充分利用输出长度完整阐释。"
            ),
            "academic": (
                "请采用**学术研究综述**风格作答：\n"
                "1. 从文献学/跨文化视角归纳异同，对比不同语种版本与著者记述差异；\n"
                "2. 引用关键原文术语与对应中文译文进行互证，逐条标注 `[#编号 · 《文件名》 第 N 页]`；\n"
                "3. 最后给出跨文献综合研判与检索覆盖盲区说明。"
            ),
            "standard": (
                "请结构化、完整地分点回答问题，覆盖检索到的关键文献，每条结论标注 `[#编号 · 《文件名》 第 N 页]`。"
            ),
        }.get(detail_level, "请全面、详尽地综合全部检索依据作答并标注出处。")

        summary_block = ("\n相关命中文档全局摘要：\n" + "\n".join(matched_summaries) + "\n") if matched_summaries else ""
        expanded_preview = {k: v for k, v in cross_map.items() if v}
        rag_trace = {
            "corpus_docs": len(docs),
            "corpus_blocks": len(blocks),
            "candidate_hits": len(scored),
            "qualified_hits": len(filtered),
            "selected_count": len(picked),
            "unique_docs_hit": len(matched_doc_ids),
            "top_similarity": citations[0]["similarity"] if citations else 0,
            "retrieval_ms": retrieval_ms,
            "base_terms": base_strong[:10],
            "cross_lingual_terms": expanded_preview,
            "settings": {
                "top_k": top_k,
                "max_per_doc": max_per_doc,
                "min_similarity": min_sim,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "detail_level": detail_level,
                "cross_lingual_expand": cross_lingual_expand,
                "show_evidence_process": show_process,
            },
        }

        catalog_str = "；".join(doc_catalog_lines)
        if len(docs) > len(doc_catalog_lines):
            catalog_str += f"……（共计 {len(docs)} 篇）"

        prompt = (
            f"检索范围概览：共扫描 {len(docs)} 篇馆藏文献、{len(blocks)} 个文本区块，跨语种召回 {len(picked)} 条高相关依据（覆盖 {len(matched_doc_ids)} 篇文献）。\n"
            f"馆藏文献样例：{catalog_str}\n"
            f"{summary_block}\n"
            f"作答要求：\n{detail_instruction}\n\n"
            "以下是按相关度排序的跨语种检索依据片段（含编号、相似度、文件名、页码与双语文本）：\n\n"
            + "\n\n".join(context_lines)
            + f"\n\n用户问题：{q}"
        )
        messages = [
            {
                "role": "system",
                "content": "你是文澜智析跨语种多文档智能检索研究助手。你必须严格依据提供的双语检索片段回答，做到全面、深入、准确、可追溯。",
            },
            {"role": "user", "content": prompt},
        ]

        runtime_info = self.resolve_runtime_llm("general")
        char_limit = (11500 if max_tokens <= 3072 else 9500) if runtime_info["is_local"] else 34000
        yield from self._stream_sse_chat(
            messages,
            citations,
            lambda ans, lbl: db.add_rag_message(
                str(uuid.uuid4()),
                "assistant",
                ans,
                scope_mode,
                resolved_ids,
                citations,
                lbl,
                rag_trace=rag_trace,
            ),
            max_tokens=max_tokens,
            temperature=temperature,
            char_limit_override=char_limit,
            rag_trace=rag_trace if show_process else None,
        )


ai_service = PaddleAIService()
