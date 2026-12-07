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
from app.services.geo_service import geo_service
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
        json_mode: bool = False,
        max_user_chars_override: int | None = None,
    ) -> str:
        runtime = self.resolve_runtime_llm(task_type)
        if runtime["is_local"]:
            self.touch()
            model_scheduler.prepare_llm(runtime["model"], is_local=True)
        url = runtime["base_url"] + "/chat/completions"
        headers = {"Authorization": f"Bearer {runtime['api_key']}"}
        default_limit = 4400 if runtime["is_local"] else 16000
        char_limit = max_user_chars_override if max_user_chars_override is not None else default_limit
        work_msgs = self._cap_messages_chars(messages, max_user_chars=char_limit)
        use_json_mode = json_mode

        for attempt in range(3):
            payload: dict[str, Any] = {
                "model": runtime["model"],
                "messages": work_msgs,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if use_json_mode:
                payload["response_format"] = {"type": "json_object"}
            resp = self._http_client.post(url, json=payload, headers=headers)
            try:
                resp.raise_for_status()
                raw = resp.json()["choices"][0]["message"]["content"]
                return _strip_think_tags(raw)
            except httpx.HTTPStatusError as exc:
                if use_json_mode and exc.response.status_code in (400, 422) and attempt < 2:
                    use_json_mode = False
                    continue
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
        emit_citations_after: bool = False,
        synth_step_base: dict[str, Any] | None = None,
        kg_extractor: Callable[[str], dict[str, Any] | None] | None = None,
        geo_extractor: Callable[[str], dict[str, Any] | None] | None = None,
    ) -> Iterator[str]:
        """Shared OpenAI-compatible SSE token streamer used by both per-doc chat and global RAG."""
        if not emit_citations_after:
            if rag_trace is not None:
                yield f"data: {json.dumps({'type': 'rag_trace', 'trace': rag_trace}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'type': 'citations', 'citations': citations}, ensure_ascii=False)}\n\n"

        runtime = self.resolve_runtime_llm("general")
        if runtime["is_local"]:
            self.touch()
        url = runtime["base_url"] + "/chat/completions"
        headers = {"Authorization": f"Bearer {runtime['api_key']}"}
        out_tokens = int(max_tokens or (4096 if runtime["is_local"] else 6144))
        if runtime["is_local"]:
            out_tokens = max(512, min(out_tokens, 8192))
        else:
            out_tokens = max(512, min(out_tokens, 16384))
        default_limit = 16000 if runtime["is_local"] else 38000
        char_limit = int(char_limit_override or default_limit)
        work_msgs = self._cap_messages_chars(messages, max_user_chars=char_limit)

        chunks: list[str] = []
        in_think = False
        pending_buf = ""
        synth_t0 = time.perf_counter()

        try:
            with model_scheduler.llm_phase(runtime["model"], is_local=runtime["is_local"], urgent=True):
                with httpx.Client(timeout=240.0) as client:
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
                                    work_msgs = self._cap_messages_chars(work_msgs, max_user_chars=max(1200, int(cur_max * 0.6)))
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
        synth_ms = round((time.perf_counter() - synth_t0) * 1000)

        if synth_step_base is not None:
            done_synth = {
                **synth_step_base,
                "status": "done",
                "duration_ms": synth_ms,
                "thought": (
                    f"{synth_step_base.get('thought', '')}\n"
                    f"已完成 {len(full_answer)} 字结构化报告撰写（模型：{runtime['label']}，用时 {round(synth_ms / 1000, 1)}s），"
                    "以下同步展开本次检索与核验的完整依据明细。"
                ).strip(),
            }
            if rag_trace is not None:
                steps_list = list(rag_trace.get("agent_steps") or [])
                steps_list = [s for s in steps_list if s.get("step") != "synthesize"] + [done_synth]
                rag_trace["agent_steps"] = steps_list
            yield f"data: {json.dumps({'type': 'agent_step', 'step': done_synth}, ensure_ascii=False)}\n\n"

        if kg_extractor is not None:
            kg_t0 = time.perf_counter()
            kg_running = {
                "step": "kg",
                "title": "力导向知识图谱构建",
                "status": "running",
                "thought": "问题涉及实体关系与多文献结构化网络，正在依据完整回答与证据抽取知识图谱节点与关系...",
            }
            yield f"data: {json.dumps({'type': 'agent_step', 'step': kg_running}, ensure_ascii=False)}\n\n"
            kg_data = kg_extractor(full_answer)
            kg_ms = round((time.perf_counter() - kg_t0) * 1000)
            if kg_data and kg_data.get("nodes"):
                if rag_trace is not None:
                    rag_trace["knowledge_graph"] = kg_data
                n_cnt = len(kg_data.get("nodes") or [])
                e_cnt = len(kg_data.get("edges") or [])
                kg_done = {
                    "step": "kg",
                    "title": "力导向知识图谱构建",
                    "status": "done",
                    "duration_ms": kg_ms,
                    "thought": f"已完成知识图谱抽取：{n_cnt} 个核心节点、{e_cnt} 条关联边，已随力导向交互视图与文字说明一并输出。",
                    "badges": [f"{n_cnt} 节点", f"{e_cnt} 条关系"],
                }
            else:
                kg_done = {
                    "step": "kg",
                    "title": "力导向知识图谱构建",
                    "status": "done",
                    "duration_ms": kg_ms,
                    "thought": "当前问题以事实/文本分析为主，已保持纯图文报告输出。",
                }
            if rag_trace is not None:
                rag_trace["agent_steps"] = list(rag_trace.get("agent_steps") or []) + [kg_done]
            yield f"data: {json.dumps({'type': 'agent_step', 'step': kg_done}, ensure_ascii=False)}\n\n"

        if geo_extractor is not None:
            map_t0 = time.perf_counter()
            map_running = {
                "step": "map",
                "title": "地名识别与真实地理定位",
                "status": "running",
                "thought": "检测到检索内容或问题涉及地理位置/地名，正在抽取并校对经纬度坐标以渲染交互式真实地图...",
            }
            yield f"data: {json.dumps({'type': 'agent_step', 'step': map_running}, ensure_ascii=False)}\n\n"
            geo_data = geo_extractor(full_answer)
            map_ms = round((time.perf_counter() - map_t0) * 1000)
            if geo_data and geo_data.get("points"):
                if rag_trace is not None:
                    rag_trace["geo_map"] = geo_data
                p_cnt = len(geo_data.get("points") or [])
                r_cnt = len(geo_data.get("routes") or [])
                badges_m = [f"{p_cnt} 处坐标定位"]
                if r_cnt:
                    badges_m.append(f"{r_cnt} 条路径")
                map_done = {
                    "step": "map",
                    "title": "地名识别与真实地理定位",
                    "status": "done",
                    "duration_ms": map_ms,
                    "thought": f"已完成地理信息核验：定位 {p_cnt} 处真实地理坐标，可在高德/OSM 地图上交互查看并跳转原文。",
                    "badges": badges_m,
                }
            else:
                map_done = {
                    "step": "map",
                    "title": "地名识别与真实地理定位",
                    "status": "done",
                    "duration_ms": map_ms,
                    "thought": "经核验当前文献依据中未包含可精确定位的实体地名，已跳过地图渲染。",
                }
            if rag_trace is not None:
                rag_trace["agent_steps"] = list(rag_trace.get("agent_steps") or []) + [map_done]
            yield f"data: {json.dumps({'type': 'agent_step', 'step': map_done}, ensure_ascii=False)}\n\n"

        if emit_citations_after:
            if rag_trace is not None:
                yield f"data: {json.dumps({'type': 'rag_trace', 'trace': rag_trace}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'type': 'citations', 'citations': citations}, ensure_ascii=False)}\n\n"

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
        plan = self._agent_plan_query(question, doc_count=0, lang_counts={}, cross_lingual_expand=True)
        return plan.get("cross_lingual_terms", {})

    def process_rag_attachment(
        self,
        att_id: str,
        filename: str,
        file_path: Path,
        content_type: str = "",
    ) -> dict[str, Any]:
        """Extract text/OCR (and optional ZH translation) from a user-uploaded chat attachment."""
        from PIL import Image
        from app.services.language_detector import detect_primary_language
        from app.services.ocr_engine import ocr_engine

        ext = file_path.suffix.lower()
        is_img = ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"} or content_type.startswith("image/")
        kind = "image" if is_img else "document"
        url = f"{settings.api_prefix}/ai/rag/attachments/{att_id}/file"
        extracted_text = ""

        try:
            if is_img:
                with Image.open(file_path) as im:
                    w, h = im.size
                try:
                    ocr_engine.ensure_vllm_awake()
                    parsed = ocr_engine._parse_with_vllm_direct(str(file_path), 0, w, h)
                    extracted_text = (parsed.markdown_content or "").strip()
                except Exception as exc:
                    logger.warning("RAG image attachment OCR failed (%s): %s", filename, exc)
            elif ext == ".pdf":
                import fitz

                parts: list[str] = []
                with fitz.open(str(file_path)) as doc:
                    for idx in range(min(len(doc), 25)):
                        txt = doc.load_page(idx).get_text("text").strip()
                        if txt:
                            parts.append(f"[第 {idx + 1} 页]\n{txt}")
                    extracted_text = "\n\n".join(parts).strip()
                    if len(extracted_text) < 60 and len(doc) > 0:
                        ocr_engine.ensure_vllm_awake()
                        ocr_parts: list[str] = []
                        for idx in range(min(len(doc), 2)):
                            pix = doc.load_page(idx).get_pixmap(dpi=160, alpha=False)
                            tmp_png = file_path.parent / f"_p{idx}.png"
                            pix.save(str(tmp_png))
                            try:
                                parsed = ocr_engine._parse_with_vllm_direct(str(tmp_png), idx, pix.width, pix.height)
                                if parsed.markdown_content.strip():
                                    ocr_parts.append(f"[第 {idx + 1} 页 OCR]\n{parsed.markdown_content.strip()}")
                            finally:
                                tmp_png.unlink(missing_ok=True)
                        if ocr_parts:
                            extracted_text = "\n\n".join(ocr_parts).strip()
            elif ext == ".docx":
                import docx

                doc_obj = docx.Document(str(file_path))
                lines = [p.text.strip() for p in doc_obj.paragraphs if p.text.strip()]
                for tbl in doc_obj.tables[:8]:
                    for row in tbl.rows:
                        cells = [c.text.strip() for c in row.cells if c.text.strip()]
                        if cells:
                            lines.append(" | ".join(cells))
                extracted_text = "\n".join(lines).strip()
            else:
                extracted_text = file_path.read_text(encoding="utf-8", errors="replace").strip()
        except Exception as exc:
            logger.warning("RAG attachment extraction failed (%s): %s", filename, exc)

        extracted_text = extracted_text[:12000]
        lang_code, lang_name, _ = detect_primary_language(extracted_text) if extracted_text else ("", "", "")
        translated_text = ""
        if extracted_text and lang_code and lang_code != "zh":
            try:
                translated_text = self.translate_text_to_zh(extracted_text[:2200], lang_name or lang_code)[:3000]
            except Exception as exc:
                logger.debug("RAG attachment translation skipped (%s): %s", filename, exc)

        preview_src = translated_text or extracted_text
        return {
            "id": att_id,
            "filename": filename,
            "kind": kind,
            "mime_type": content_type,
            "url": url,
            "extracted_text": extracted_text,
            "translated_text": translated_text,
            "preview_text": preview_src[:240],
            "char_count": len(extracted_text),
            "language_name": lang_name or ("图片内容" if is_img else "文本"),
        }

    def _agent_plan_query(
        self,
        question: str,
        doc_count: int,
        lang_counts: dict[str, int],
        cross_lingual_expand: bool = True,
        memory_summary: str = "",
        kg_mode: str = "auto",
        map_mode: str = "auto",
    ) -> dict[str, Any]:
        """Decompose user query into sub-queries, memory-aware reasoning, cross-lingual terms, KG & map decisions."""
        lang_desc = "、".join(f"{k}({v}篇)" for k, v in list(lang_counts.items())[:8]) or "多语种文献"
        lang_rule = (
            '2. "cross_lingual_terms" 列出 zh/en/ru/de/fr 五个语种各自 5~8 个简洁单词级核心词汇（优先单词而非长短语，如风/雨/雷/电/cloud/rain/thunder/ветер/regen，不含停用词）；\n'
            if cross_lingual_expand
            else '2. "cross_lingual_terms" 可返回空对象 {}；\n'
        )
        mem_hint = f"\n【前置对话记忆】\n{memory_summary}\n" if memory_summary else ""
        prompt = (
            f"你是“文澜智析”多语种档案研究智能体的任务规划器。当前检索库包含 {doc_count} 篇文献（语种分布：{lang_desc}）。\n"
            f"{mem_hint}"
            "请针对用户问题进行深度意图解析与多步检索规划，严格只输出一个合法 JSON 对象（不要 markdown 代码块），结构如下：\n"
            "{\n"
            '  "intent": "一句话概括问题类型与研究目标",\n'
            '  "thinking": "2~3句智能体思考分析：阐明为何这样拆解、如何结合前置对话记忆（如有）、需跨哪些语种检索",\n'
            '  "needs_kg": true,\n'
            '  "kg_reason": "一句话判断该问题是否适合用知识图谱展示实体/概念/文献关联网络及原因",\n'
            '  "needs_map": false,\n'
            '  "map_reason": "一句话判断该问题是否涉及地名、城市、国家、地域分布或路线轨迹及是否适合地图可视化",\n'
            '  "sub_queries": [\n'
            '    {"title": "子任务1标题", "focus": "检索聚焦点", "keywords": ["关键词1", "关键词2"]},\n'
            '    {"title": "子任务2标题", "focus": "检索聚焦点", "keywords": ["关键词3", "关键词4"]}\n'
            "  ],\n"
            '  "cross_lingual_terms": {"zh": [], "en": [], "ru": [], "de": [], "fr": []}\n'
            "}\n"
            "要求：\n"
            "1. sub_queries 拆解为 2~4 个互不重叠的分析维度或子问题；\n"
            f"{lang_rule}"
            "3. 若问题涉及多人物/多概念/多文献关联对比、演化脉络或系统分类，则 needs_kg=true；若是简单释义、单条事实或直译核对，则 needs_kg=false；\n"
            "4. 若问题涉及地点、地名、产地、历史郡县/城市、国家地域对比、迁徙/传播路径，则 needs_map=true；\n"
            "5. thinking 必须体现严谨的研究思路与多文档覆盖意识。\n\n"
            f"用户问题：{question}"
        )
        base_strong, _, _ = self._tokenize_multilingual(question)
        kg_keywords = ("图谱", "关系", "网络", "脉络", "对比", "演变", "体系", "结构", "关联", "总结", "全面")
        map_keywords = ("地图", "地名", "地点", "位置", "地理", "分布", "路线", "轨迹", "起源", "哪里", "何处", "城市", "国家", "省份", "地域")
        heuristic_kg = any(kw in question for kw in kg_keywords)
        heuristic_map = any(kw in question for kw in map_keywords) or bool(geo_service.scan_text_mentions(question, max_hits=2))
        fallback = {
            "intent": "跨语种多文档综合研究与溯源",
            "thinking": (
                f"用户问题涉及多维度文献梳理（当前范围共 {doc_count} 篇，语种：{lang_desc}）。"
                "智能体将问题拆解为核心概念检索与跨文献对比分析两个子任务，并通过多语种同义词扩展与二轮补召回避免遗漏非中文原始记述。"
            ),
            "needs_kg": heuristic_kg if kg_mode == "auto" else (kg_mode == "always"),
            "kg_reason": "问题涉及多文献/多实体交叉关联，适合以力导向知识图谱辅助可视化。" if heuristic_kg else "问题聚焦具体事实查询。",
            "needs_map": heuristic_map if map_mode == "auto" else (map_mode == "always"),
            "map_reason": "涉及地名或地理空间分布，适合渲染交互式地图标注位置与出处。" if heuristic_map else "问题未显式指定地理坐标查询。",
            "sub_queries": [
                {"title": "核心概念与直接记述定位", "focus": question[:40], "keywords": base_strong[:6] or [question[:12]]},
                {"title": "跨语种异名同义与对比综合", "focus": "不同语种文献中的关联描写与异同", "keywords": base_strong[:4]},
            ],
            "cross_lingual_terms": {},
        }
        try:
            raw = self._chat_completion(
                [
                    {"role": "system", "content": "只输出严格合法的单 JSON 对象，用作智能体研究规划。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.15,
                max_tokens=1100,
                task_type="general",
                json_mode=True,
            )
            m = re.search(r"\{[\s\S]*\}", raw)
            if m:
                raw_json = m.group(0)
                data = None
                try:
                    data = json.loads(raw_json)
                except json.JSONDecodeError:
                    repaired = raw_json
                    repaired = re.sub(r'",\s*、\s*"', '", "', repaired)
                    repaired = re.sub(r'"\s*、\s*"', '", "', repaired)
                    repaired = re.sub(r'([\]}"\d])\s*、\s*', r'\1, ', repaired)
                    repaired = re.sub(r',\s*、\s*', ', ', repaired)
                    repaired = re.sub(r',\s*([\]}])', r'\1', repaired)
                    try:
                        data = json.loads(repaired)
                    except json.JSONDecodeError:
                        data = None
                if isinstance(data, dict):
                    cross_out: dict[str, list[str]] = {}
                    raw_ct = data.get("cross_lingual_terms") or {}
                    if isinstance(raw_ct, dict) and cross_lingual_expand:
                        for lang in ("zh", "en", "ru", "de", "fr", "km"):
                            vals = raw_ct.get(lang)
                            if isinstance(vals, list):
                                cleaned: list[str] = []
                                for v in vals:
                                    sv = str(v).strip().lower()
                                    if not sv:
                                        continue
                                    cleaned.append(sv)
                                    if lang != "zh" and " " in sv:
                                        for part in sv.split():
                                            if len(part) >= 3:
                                                cleaned.append(part)
                                if cleaned:
                                    cross_out[lang] = list(dict.fromkeys(cleaned[:14]))
                    raw_subs = data.get("sub_queries") or []
                    subs_out: list[dict[str, Any]] = []
                    if isinstance(raw_subs, list):
                        for sq in raw_subs[:4]:
                            if isinstance(sq, dict) and str(sq.get("title") or "").strip():
                                kws = [str(k).strip().lower() for k in (sq.get("keywords") or []) if str(k).strip()]
                                subs_out.append(
                                    {
                                        "title": str(sq.get("title")).strip()[:48],
                                        "focus": str(sq.get("focus") or "").strip()[:100],
                                        "keywords": list(dict.fromkeys(kws[:8])),
                                    }
                                )
                    ai_kg = bool(data.get("needs_kg", heuristic_kg))
                    if kg_mode == "always":
                        final_kg = True
                    elif kg_mode == "off":
                        final_kg = False
                    else:
                        final_kg = ai_kg or heuristic_kg
                    ai_map = bool(data.get("needs_map", heuristic_map))
                    if map_mode == "always":
                        final_map = True
                    elif map_mode == "off":
                        final_map = False
                    else:
                        final_map = ai_map or heuristic_map
                    return {
                        "intent": str(data.get("intent") or fallback["intent"]).strip()[:80],
                        "thinking": str(data.get("thinking") or fallback["thinking"]).strip()[:380],
                        "needs_kg": final_kg,
                        "kg_reason": str(data.get("kg_reason") or fallback["kg_reason"]).strip()[:140],
                        "needs_map": final_map,
                        "map_reason": str(data.get("map_reason") or fallback["map_reason"]).strip()[:140],
                        "sub_queries": subs_out or fallback["sub_queries"],
                        "cross_lingual_terms": cross_out,
                    }
        except Exception as exc:
            logger.debug("Agent query planning fallback triggered: %s", exc)
        return fallback

    def _collect_rag_images(
        self,
        blocks: list[dict[str, Any]],
        picked: list[dict[str, Any]],
        doc_map: dict[str, dict[str, Any]],
        query_text: str,
        weighted_terms: dict[str, tuple[float, bool]],
        max_images: int = 8,
    ) -> list[dict[str, Any]]:
        """Retrieve relevant cropped figure blocks and page illustrations linked to matched evidence."""
        page_texts: dict[tuple[str, int], list[str]] = {}
        fig_blocks: list[dict[str, Any]] = []
        for b in blocks:
            did = b["document_id"]
            pidx = b["page_index"]
            txt = (b.get("translated_content") or b.get("edited_content") or b.get("content") or "").strip()
            if txt:
                page_texts.setdefault((did, pidx), []).append(txt)
            if (b.get("image_path") or "").strip():
                fig_blocks.append(b)

        picked_pages: dict[tuple[str, int], dict[str, Any]] = {}
        picked_docs: dict[str, float] = {}
        for item in picked:
            key = (item["document_id"], item["page_index"])
            if key not in picked_pages or item["similarity"] > picked_pages[key]["similarity"]:
                picked_pages[key] = item
            picked_docs[item["document_id"]] = max(picked_docs.get(item["document_id"], 0.0), item["similarity"])

        images: list[dict[str, Any]] = []
        seen_urls: set[str] = set()
        scored_figs: list[tuple[float, dict[str, Any], str]] = []
        want_visual = any(w in query_text for w in ("图", "插图", "图片", "版画", "画像", "截图", "figure", "image"))
        terms = [t for t, _ in list(weighted_terms.items())[:18] if len(t) >= 2]

        for fb in fig_blocks:
            did = fb["document_id"]
            pidx = fb["page_index"]
            d_obj = doc_map.get(did, {})
            fname = d_obj.get("filename", "")
            page_txt = "\n".join(page_texts.get((did, pidx), []))
            cap = (fb.get("translated_content") or fb.get("content") or page_txt or fname).strip()
            hay = f"{fname}\n{cap}".lower()
            sc = 0.0
            if (did, pidx) in picked_pages:
                sc += 60.0 + picked_pages[(did, pidx)]["similarity"] * 30.0
            elif did in picked_docs:
                sc += 18.0 + picked_docs[did] * 12.0
            term_hits = sum(1 for t in terms if t in hay)
            sc += term_hits * 7.5
            if sc > (0.0 if want_visual else 12.0):
                scored_figs.append((sc, fb, cap[:180]))

        scored_figs.sort(key=lambda x: x[0], reverse=True)
        for sc, fb, cap in scored_figs:
            did = fb["document_id"]
            pidx = fb["page_index"]
            url = f"{settings.api_prefix}/documents/{did}/blocks/{fb['id']}/image"
            if url in seen_urls:
                continue
            seen_urls.add(url)
            d_obj = doc_map.get(did, {})
            sim_pct = min(99, max(35, int(round(min(1.0, sc / 95.0) * 100))))
            images.append(
                {
                    "rank": len(images) + 1,
                    "kind": "figure",
                    "url": url,
                    "document_id": did,
                    "filename": d_obj.get("filename", ""),
                    "page_index": pidx,
                    "page_number": pidx + 1,
                    "block_id": fb["id"],
                    "caption": cap or f"《{d_obj.get('filename', '')}》第 {pidx + 1} 页插图",
                    "similarity": sim_pct,
                }
            )
            if len(images) >= max_images:
                break

        # Supplement with original page images from top matched pages when few figure crops matched
        if len(images) < 4:
            for item in picked:
                did = item["document_id"]
                pidx = item["page_index"]
                url = f"{settings.api_prefix}/documents/{did}/pages/{pidx}/image?kind=original"
                if url in seen_urls:
                    continue
                seen_urls.add(url)
                cap = (item["zh"] or item["orig"] or item["filename"])[:160]
                images.append(
                    {
                        "rank": len(images) + 1,
                        "kind": "page",
                        "url": url,
                        "document_id": did,
                        "filename": item["filename"],
                        "page_index": pidx,
                        "page_number": pidx + 1,
                        "block_id": item["block_id"],
                        "caption": cap,
                        "similarity": int(round(item["similarity"] * 100)),
                    }
                )
                if len(images) >= min(max_images, 5):
                    break

        return images

    def _extract_rag_knowledge_graph(
        self,
        question: str,
        answer_text: str,
        citations: list[dict[str, Any]],
        kg_reason: str = "",
        base_subgraph: dict[str, Any] | None = None,
        ontology: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Extract structured entities & relations aligned with ontology and merged with GraphRAG multi-hop subgraph."""
        cite_brief = "\n".join(
            f"- 《{c.get('filename', '')}》(第{c.get('page_number', 1)}页, {c.get('language_name', '')}): {str(c.get('zh_excerpt') or c.get('excerpt') or '')[:100]}"
            for c in citations[:12]
        )
        ent_types_str = "|".join(e["name"] for e in ((ontology or {}).get("entity_types") or [])) or "原典作品|核心人物|译者与学者|出版译本与刊物|故事母题|文化意象与器物|地理空间|跨文化事件"
        rel_types_str = "、".join(r["name"] for r in ((ontology or {}).get("relation_types") or []))
        prompt = (
            "请基于以下领域本体、研究问答结论与文献依据，抽取结构化知识图谱 JSON（用于前端力导向图可视化），严格只输出一个 JSON 对象：\n"
            "{\n"
            '  "title": "知识图谱主题名称",\n'
            '  "summary": "2~3句简明文字说明：解读图谱核心聚类结构、主要关联链路与研究发现",\n'
            '  "nodes": [\n'
            f'    {{"id": "n1", "label": "简短实体名(<=16字)", "category": "{ent_types_str}", "weight": 4, "desc": "实体简述"}}\n'
            "  ],\n"
            '  "edges": [\n'
            '    {"source": "n1", "target": "n2", "relation": "关系短标签(<=8字)"}\n'
            "  ]\n"
            "}\n"
            "要求：\n"
            "1. 提取 8~16 个关键节点（优先对齐上述本体类别）和 8~24 条强关联边"
            + (f"（推荐关系词：{rel_types_str}）" if rel_types_str else "")
            + "；\n"
            "2. edges 的 source 和 target 必须严格匹配 nodes 中已定义的 id；\n"
            "3. label 与 relation 简洁明了，不要过长。\n\n"
            f"用户问题：{question}\n"
            f"分析原因：{kg_reason}\n\n"
            f"参考依据文献：\n{cite_brief}\n\n"
            f"问答分析正文摘要：\n{answer_text[:3200]}"
        )
        try:
            raw = self._chat_completion(
                [
                    {"role": "system", "content": "只输出严格合法的单 JSON 对象，用作知识图谱三元组抽取。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.15,
                max_tokens=1500,
                task_type="general",
                json_mode=True,
            )
            m = re.search(r"\{[\s\S]*\}", raw)
            if not m:
                return None
            raw_json = m.group(0)
            try:
                data = json.loads(raw_json)
            except json.JSONDecodeError:
                repaired = re.sub(r'",\s*、\s*"', '", "', raw_json)
                repaired = re.sub(r',\s*([\]}])', r'\1', repaired)
                data = json.loads(repaired)
            if not isinstance(data, dict):
                return None

            raw_nodes = data.get("nodes") or []
            nodes_out: list[dict[str, Any]] = []
            valid_ids: set[str] = set()
            label_to_id: dict[str, str] = {}
            for idx, nd in enumerate(raw_nodes[:20]):
                if not isinstance(nd, dict):
                    continue
                lbl = str(nd.get("label") or "").strip()[:28]
                if not lbl:
                    continue
                nid = str(nd.get("id") or f"n{idx + 1}").strip()
                if nid in valid_ids:
                    nid = f"n{idx + 1}"
                valid_ids.add(nid)
                label_to_id[lbl] = nid
                cat = str(nd.get("category") or "概念").strip()[:12]
                wt = max(1, min(6, int(nd.get("weight") or 2)))
                nodes_out.append(
                    {
                        "id": nid,
                        "label": lbl,
                        "category": cat,
                        "weight": wt,
                        "desc": str(nd.get("desc") or "").strip()[:140],
                    }
                )

            edges_out: list[dict[str, Any]] = []
            seen_edges: set[tuple[str, str, str]] = set()
            for ed in (data.get("edges") or [])[:30]:
                if not isinstance(ed, dict):
                    continue
                src = str(ed.get("source") or "").strip()
                tgt = str(ed.get("target") or "").strip()
                src = src if src in valid_ids else label_to_id.get(src, "")
                tgt = tgt if tgt in valid_ids else label_to_id.get(tgt, "")
                rel = str(ed.get("relation") or "关联").strip()[:14]
                if src and tgt and src != tgt and (src, tgt, rel) not in seen_edges:
                    seen_edges.add((src, tgt, rel))
                    edges_out.append({"source": src, "target": tgt, "relation": rel})

            # Merge grounded GraphRAG library subgraph entities/triples cleanly so persistent KG & citations reinforce the answer graph
            if isinstance(base_subgraph, dict) and base_subgraph.get("nodes"):
                for bn in base_subgraph["nodes"][:14]:
                    if not isinstance(bn, dict):
                        continue
                    blbl = str(bn.get("label") or "").strip()
                    if not blbl:
                        continue
                    if blbl in label_to_id:
                        existing_id = label_to_id[blbl]
                        for nd_o in nodes_out:
                            if nd_o["id"] == existing_id:
                                if bn.get("evidences"):
                                    nd_o["evidences"] = bn["evidences"]
                                if bn.get("document_ids"):
                                    nd_o["document_ids"] = bn["document_ids"]
                                    nd_o["doc_count"] = bn.get("doc_count") or len(bn["document_ids"])
                                break
                    elif len(nodes_out) < 22:
                        nid = str(bn.get("id") or f"g{len(nodes_out) + 1}")
                        if nid in valid_ids:
                            nid = f"g{len(nodes_out) + 1}"
                        valid_ids.add(nid)
                        label_to_id[blbl] = nid
                        nodes_out.append(
                            {
                                "id": nid,
                                "label": blbl[:24],
                                "category": str(bn.get("category") or "概念"),
                                "weight": int(bn.get("weight") or 3),
                                "desc": str(bn.get("desc") or "")[:140],
                                "document_ids": list(bn.get("document_ids") or []),
                                "doc_count": int(bn.get("doc_count") or 1),
                                "evidences": list(bn.get("evidences") or []),
                            }
                        )
                base_id_to_lbl = {bn["id"]: bn.get("label", "") for bn in base_subgraph["nodes"] if isinstance(bn, dict)}
                for be in (base_subgraph.get("edges") or [])[:20]:
                    if not isinstance(be, dict):
                        continue
                    sl = base_id_to_lbl.get(be.get("source", ""), "")
                    tl = base_id_to_lbl.get(be.get("target", ""), "")
                    s_id = label_to_id.get(sl, "")
                    t_id = label_to_id.get(tl, "")
                    rel_b = str(be.get("relation") or "关联")[:14]
                    if s_id and t_id and s_id != t_id and (s_id, t_id, rel_b) not in seen_edges:
                        seen_edges.add((s_id, t_id, rel_b))
                        edges_out.append(
                            {
                                "source": s_id,
                                "target": t_id,
                                "relation": rel_b,
                                "desc": str(be.get("desc") or "")[:140],
                                "evidences": list(be.get("evidences") or []),
                            }
                        )

            if len(nodes_out) < 3:
                return base_subgraph if (base_subgraph and len(base_subgraph.get("nodes") or []) >= 2) else None
            return {
                "title": str(data.get("title") or "文献关联知识图谱").strip()[:60],
                "summary": str(data.get("summary") or "").strip()[:360],
                "nodes": nodes_out,
                "edges": edges_out,
            }
        except Exception as exc:
            logger.debug("KG extraction skipped: %s", exc)
            return base_subgraph if (base_subgraph and len(base_subgraph.get("nodes") or []) >= 2) else None

    @staticmethod
    def _parse_year_int(val: Any, fallback_text: str = "") -> int | None:
        if isinstance(val, int) and 500 <= val <= 2100:
            return val
        if isinstance(val, str) and val.strip():
            m = re.search(r"(1\d{3}|20\d{2}|[5-9]\d{2})", val)
            if m:
                return int(m.group(1))
        if fallback_text:
            m2 = re.search(r"(1[5-9]\d{2}|20[0-2]\d)", fallback_text)
            if m2:
                return int(m2.group(1))
        return None

    @staticmethod
    def _normalize_stage(raw: Any) -> str:
        s = str(raw or "").strip().lower()
        if any(k in s for k in ("origin", "源", "诞生", "成书", "创作", "出发", "发源")):
            return "origin"
        if any(k in s for k in ("trans", "译", "出版", "刊行", "编译", "版")):
            return "translation"
        if any(k in s for k in ("diffus", "传播", "流播", "流传", "迁徙", "传入")):
            return "diffusion"
        return "mention"

    @staticmethod
    def _normalize_dimension(raw: Any, stage_type: str = "", context_text: str = "") -> str:
        s = str(raw or "").strip().lower()
        if any(k in s for k in ("origin", "发源", "原典", "源头", "诞生", "祖本")):
            return "origin"
        if any(k in s for k in ("evol", "演绎", "流变", "母题", "改编", "变体", "改写", "重述", "戏仿")):
            return "evolution"
        if any(k in s for k in ("transl", "出版", "传译", "译介", "刊行", "版本", "序跋", "印行")):
            return "translation"
        if any(k in s for k in ("cultur", "文化", "交游", "学术", "接受", "研究", "流播", "传播")):
            return "cultural"
        if any(k in s for k in ("narr", "故事", "叙事", "发生", "情节", "游历", "行迹", "剧情")):
            return "narrative"
        # Contextual inference when explicit dimension missing
        ctx = f"{stage_type} {context_text}".lower()
        if stage_type == "origin":
            return "origin"
        if stage_type == "translation" or any(k in ctx for k in ("译", "版", "刊", "出版社", "press", "verlag", "translated")):
            return "translation"
        if any(k in ctx for k in ("改编", "演绎", "流变", "变体", "重写", "重述", "衍生", "化用")):
            return "evolution"
        if stage_type == "diffusion" or any(k in ctx for k in ("传播", "接受", "汉学", "学术", "跨文化", "交流")):
            return "cultural"
        return "narrative"

    @staticmethod
    def _format_geo_evidence(cite: dict[str, Any], doc_map: dict[str, dict[str, Any]]) -> dict[str, Any]:
        did = str(cite.get("document_id") or "")
        pidx = int(cite.get("page_index") or 0)
        zh_exc = str(cite.get("zh_excerpt") or cite.get("excerpt") or cite.get("context") or "").strip()
        orig_exc = str(cite.get("orig_excerpt") or "").strip()
        if orig_exc == zh_exc:
            orig_exc = ""
        return {
            "document_id": did,
            "filename": str(cite.get("filename") or (doc_map.get(did) or {}).get("filename") or ""),
            "page_index": pidx,
            "page_number": int(cite.get("page_number") or (pidx + 1)),
            "block_id": str(cite.get("block_id") or ""),
            "excerpt": (zh_exc or orig_exc)[:220],
            "orig_excerpt": orig_exc[:180],
        }

    def _collect_geo_evidences(
        self,
        item: dict[str, Any],
        match_terms: list[str],
        citations_by_rank: dict[int, dict[str, Any]],
        fallback_items: list[dict[str, Any]],
        doc_map: dict[str, dict[str, Any]],
        limit: int = 3,
    ) -> tuple[list[dict[str, Any]], bool]:
        evidences: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, int, str]] = set()
        direct_hit = False

        def _add_ev(ev: dict[str, Any], is_direct: bool) -> None:
            nonlocal direct_hit
            if not ev.get("document_id"):
                return
            key = (ev["document_id"], int(ev.get("page_index") or 0), str(ev.get("block_id") or ""))
            if key in seen_keys:
                return
            seen_keys.add(key)
            evidences.append(ev)
            if is_direct:
                direct_hit = True

        # 1. Explicit rank references from LLM (evidence_ranks list + citation_rank)
        ranks: list[int] = []
        raw_ranks = item.get("evidence_ranks")
        if isinstance(raw_ranks, list):
            for rk in raw_ranks:
                if isinstance(rk, int) and rk not in ranks:
                    ranks.append(rk)
                elif isinstance(rk, str) and rk.isdigit() and int(rk) not in ranks:
                    ranks.append(int(rk))
        rk_single = item.get("citation_rank")
        if isinstance(rk_single, int) and rk_single not in ranks:
            ranks.insert(0, rk_single)
        for rk in ranks:
            if rk in citations_by_rank:
                _add_ev(self._format_geo_evidence(citations_by_rank[rk], doc_map), True)
                if len(evidences) >= limit:
                    return evidences, direct_hit

        # 2. Direct item document reference
        if item.get("document_id") and str(item["document_id"]) in doc_map:
            _add_ev(self._format_geo_evidence(item, doc_map), True)
            if len(evidences) >= limit:
                return evidences, direct_hit

        # 3. Textual grounding scan across fallback_items by place names / figures
        clean_terms = [t.strip().lower() for t in match_terms if t and len(t.strip()) >= 2]
        if clean_terms and fallback_items:
            for fb in fallback_items:
                txt_fb = (
                    f"{fb.get('zh_excerpt', '')} {fb.get('orig_excerpt', '')} "
                    f"{fb.get('excerpt', '')} {fb.get('filename', '')}"
                ).lower()
                if any(term in txt_fb for term in clean_terms):
                    _add_ev(self._format_geo_evidence(fb, doc_map), True)
                    if len(evidences) >= limit:
                        return evidences, direct_hit

        # 4. Contextual fallback if still empty
        if not evidences and fallback_items:
            _add_ev(self._format_geo_evidence(fallback_items[0], doc_map), False)

        return evidences, direct_hit

    @staticmethod
    def _normalize_figures(raw: Any) -> list[str]:
        out: list[str] = []
        if isinstance(raw, str):
            raw = [x.strip() for x in re.split(r"[,，、;；/]+", raw) if x.strip()]
        if isinstance(raw, list):
            for x in raw:
                sx = str(x or "").strip()[:32]
                if sx and sx not in out:
                    out.append(sx)
        return out[:6]

    def _build_geo_map_from_candidates(
        self,
        title: str,
        summary: str,
        raw_places: list[dict[str, Any]],
        raw_routes: list[dict[str, Any]],
        citations_by_rank: dict[int, dict[str, Any]],
        fallback_items: list[dict[str, Any]],
        doc_map: dict[str, dict[str, Any]],
    ) -> dict[str, Any] | None:
        """Resolve extracted place entries through GeoService with DH dimensions, interpretations, and multi-evidence citations."""
        points_out: list[dict[str, Any]] = []
        seen_coord_keys: dict[str, int] = {}
        name_to_pid: dict[str, str] = {}

        for idx, pl in enumerate(raw_places[:32]):
            if not isinstance(pl, dict):
                continue
            pname = str(pl.get("name") or "").strip()[:32]
            mquery = str(pl.get("modern_query") or pname).strip()[:64]
            if not pname and not mquery:
                continue
            geo = geo_service.geocode(
                pname or mquery,
                modern_query=mquery,
                fallback_lat=pl.get("lat"),
                fallback_lng=pl.get("lng"),
            )
            if not geo:
                continue
            coord_key = f"{round(float(geo['lat']), 3)}:{round(float(geo['lng']), 3)}:{geo.get('modern_name', '')}"
            figs = self._normalize_figures(pl.get("figures") or pl.get("figure") or pl.get("actor"))
            match_terms = [pname, mquery, str(geo.get("modern_name") or ""), *figs[:2]]
            evidences, is_direct = self._collect_geo_evidences(
                pl, match_terms, citations_by_rank, fallback_items, doc_map, limit=3
            )
            lead_cite = evidences[0] if evidences else {}
            time_lbl = str(pl.get("time_label") or pl.get("time") or "").strip()[:36]
            yr = self._parse_year_int(pl.get("year"), f"{time_lbl} {lead_cite.get('filename', '')}")
            if not time_lbl and yr:
                time_lbl = f"{yr}年"
            stage = self._normalize_stage(pl.get("stage_type") or pl.get("stage") or pl.get("category"))
            ev_sum = str(pl.get("event_summary") or pl.get("context") or "").strip()[:180]
            interp = str(pl.get("interpretation") or pl.get("explanation") or ev_sum or pl.get("context") or "").strip()[:300]
            dim = self._normalize_dimension(
                pl.get("dimension") or pl.get("dh_dimension"),
                stage_type=stage,
                context_text=f"{ev_sum} {interp} {pl.get('category', '')}",
            )
            confidence = "依据直证" if is_direct else "语境互证"

            if coord_key in seen_coord_keys:
                existing_idx = seen_coord_keys[coord_key]
                existing_pt = points_out[existing_idx]
                existing_pid = existing_pt["id"]
                if pname:
                    name_to_pid[pname] = existing_pid
                merged_figs = list(dict.fromkeys([*(existing_pt.get("figures") or []), *figs]))[:6]
                existing_pt["figures"] = merged_figs
                if yr and (not existing_pt.get("year") or yr < existing_pt["year"]):
                    existing_pt["year"] = yr
                    if time_lbl:
                        existing_pt["time_label"] = time_lbl
                if len(ev_sum) > len(existing_pt.get("event_summary") or ""):
                    existing_pt["event_summary"] = ev_sum
                    existing_pt["context"] = ev_sum
                if len(interp) > len(existing_pt.get("interpretation") or ""):
                    existing_pt["interpretation"] = interp
                if existing_pt.get("dimension") == "narrative" and dim in ("origin", "evolution", "translation", "cultural"):
                    existing_pt["dimension"] = dim
                if confidence == "依据直证":
                    existing_pt["confidence"] = "依据直证"
                # Merge multi-evidences uniquely up to 4
                ex_evs = list(existing_pt.get("evidences") or [])
                ex_keys = {(e.get("document_id"), int(e.get("page_index") or 0), str(e.get("block_id") or "")) for e in ex_evs}
                for nev in evidences:
                    ek = (nev.get("document_id"), int(nev.get("page_index") or 0), str(nev.get("block_id") or ""))
                    if ek not in ex_keys and len(ex_evs) < 4:
                        ex_keys.add(ek)
                        ex_evs.append(nev)
                existing_pt["evidences"] = ex_evs
                continue

            pid = str(pl.get("id") or f"p{len(points_out) + 1}").strip()
            seen_coord_keys[coord_key] = len(points_out)
            name_to_pid[pname or mquery] = pid
            name_to_pid[str(geo.get("modern_name") or pname)] = pid
            points_out.append(
                {
                    "id": pid,
                    "name": pname or str(geo.get("modern_name") or mquery),
                    "modern_name": str(geo.get("modern_name") or pname),
                    "lat": float(geo["lat"]),
                    "lng": float(geo["lng"]),
                    "country": str(geo.get("country") or ""),
                    "admin_level": str(geo.get("admin_level") or "地点"),
                    "category": str(pl.get("category") or geo.get("admin_level") or "地名").strip()[:18],
                    "stage_type": stage,
                    "dimension": dim,
                    "year": yr,
                    "time_label": time_lbl,
                    "figures": figs,
                    "event_summary": ev_sum,
                    "interpretation": interp or ev_sum,
                    "confidence": confidence,
                    "source": str(geo.get("source") or "权威地理库"),
                    "context": ev_sum or interp[:180],
                    "evidences": evidences,
                    **lead_cite,
                }
            )

        if not points_out:
            return None

        # Sort points chronologically when temporal years exist so timeline playback moves in historical order
        points_out.sort(key=lambda p: (0 if p.get("year") is not None else 1, p.get("year") or 9999))

        valid_pids = {p["id"] for p in points_out}
        pt_by_id = {p["id"]: p for p in points_out}
        routes_out: list[dict[str, Any]] = []
        seen_routes: set[tuple[str, str, str]] = set()
        for r_idx, rt in enumerate(raw_routes[:32], 1):
            if not isinstance(rt, dict):
                continue
            src = str(rt.get("from_id") or rt.get("source") or "").strip()
            tgt = str(rt.get("to_id") or rt.get("target") or "").strip()
            src = src if src in valid_pids else name_to_pid.get(src, "")
            tgt = tgt if tgt in valid_pids else name_to_pid.get(tgt, "")
            lbl = str(rt.get("label") or rt.get("relation") or "文化传播").strip()[:32]
            if src and tgt and src != tgt and (src, tgt, lbl) not in seen_routes:
                seen_routes.add((src, tgt, lbl))
                src_pt = pt_by_id[src]
                tgt_pt = pt_by_id[tgt]
                r_time = str(rt.get("time_label") or rt.get("time") or tgt_pt.get("time_label") or "").strip()[:32]
                r_type = self._normalize_dimension(
                    rt.get("route_type") or rt.get("dimension"),
                    stage_type=tgt_pt.get("stage_type") or "",
                    context_text=f"{lbl} {rt.get('interpretation', '')} {tgt_pt.get('dimension', '')}",
                )
                r_actor = str(rt.get("actor") or "").strip()[:36]
                if not r_actor and tgt_pt.get("figures"):
                    r_actor = "、".join(tgt_pt["figures"][:2])
                r_work = str(rt.get("work") or tgt_pt.get("filename") or "").strip()[:56]
                r_interp = str(rt.get("interpretation") or rt.get("explanation") or "").strip()[:280]
                if not r_interp:
                    r_interp = (
                        f"从{src_pt['name']}至{tgt_pt['name']}：{lbl}"
                        + (f"（代表人物：{r_actor}）" if r_actor else "")
                        + (f"，见诸文献《{r_work}》" if r_work else "")
                    )[:280]
                r_evidences, _ = self._collect_geo_evidences(
                    rt,
                    [src_pt["name"], tgt_pt["name"], r_actor, r_work],
                    citations_by_rank,
                    fallback_items,
                    doc_map,
                    limit=2,
                )
                if not r_evidences and tgt_pt.get("evidences"):
                    r_evidences = list(tgt_pt["evidences"])[:2]
                routes_out.append(
                    {
                        "from_id": src,
                        "to_id": tgt,
                        "order": int(rt.get("order") or (len(routes_out) + 1)),
                        "label": lbl,
                        "time_label": r_time,
                        "actor": r_actor,
                        "work": r_work,
                        "route_type": r_type,
                        "interpretation": r_interp,
                        "evidences": r_evidences,
                    }
                )

        # Auto-synthesize chronological route chain if points have years/stages and no explicit routes were extracted
        if not routes_out and len(points_out) >= 2:
            dated = [p for p in points_out if p.get("year") is not None]
            chain = dated if len(dated) >= 2 else points_out[:6]
            for i in range(len(chain) - 1):
                a, b = chain[i], chain[i + 1]
                r_type = b.get("dimension") or ("translation" if b.get("stage_type") == "translation" else "cultural")
                if r_type == "origin":
                    r_type = "cultural"
                r_label_map = {
                    "narrative": f"叙事流转至{b['name']}",
                    "evolution": f"母题演绎至{b['name']}",
                    "translation": f"出版传译至{b['name']}",
                    "cultural": f"文化传播至{b['name']}",
                }
                routes_out.append(
                    {
                        "from_id": a["id"],
                        "to_id": b["id"],
                        "order": i + 1,
                        "label": r_label_map.get(r_type, f"传播至{b['name']}"),
                        "time_label": b.get("time_label") or "",
                        "actor": "、".join(b.get("figures") or [])[:32],
                        "work": str(b.get("filename") or "")[:48],
                        "route_type": r_type,
                        "interpretation": b.get("interpretation") or b.get("event_summary") or f"按年代线索从{a['name']}推演至{b['name']}",
                        "evidences": list(b.get("evidences") or [])[:2],
                    }
                )

        years = [int(p["year"]) for p in points_out if isinstance(p.get("year"), int)]
        timeline_span = f"{min(years)} — {max(years)}" if len(years) >= 2 and min(years) != max(years) else (f"{years[0]}年" if years else "")
        all_figs: list[str] = []
        for p in points_out:
            for fg in p.get("figures") or []:
                if fg not in all_figs:
                    all_figs.append(fg)

        return {
            "title": (title or "数字人文时空传播与译介图谱").strip()[:64],
            "summary": (summary or f"共定位 {len(points_out)} 处数字人文地理节点与 {len(routes_out)} 条流变路径，支持分层筛选、依据溯源与智能体追问。").strip()[:380],
            "timeline_span": timeline_span,
            "key_figures": all_figs[:12],
            "points": points_out,
            "routes": routes_out,
        }

    @staticmethod
    def _parse_geo_json_tolerant(raw: str) -> dict[str, Any]:
        """Parse JSON object from LLM output, recovering valid items even if trailing tokens truncated."""
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw or "").strip())
        m = re.search(r"\{[\s\S]*", cleaned)
        if not m:
            return {}
        raw_json = m.group(0)
        for cand in (
            raw_json,
            re.sub(r',\s*([\]}])', r'\1', re.sub(r'",\s*、\s*"', '", "', raw_json)),
        ):
            try:
                parsed = json.loads(cand)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass
        # Partial recovery for truncated JSON arrays ("places" / "routes")
        out: dict[str, Any] = {}
        tm = re.search(r'"title"\s*:\s*"([^"]*)"', raw_json)
        sm = re.search(r'"summary"\s*:\s*"([^"]*)"', raw_json)
        if tm:
            out["title"] = tm.group(1)
        if sm:
            out["summary"] = sm.group(1)
        decoder = json.JSONDecoder()
        for key in ("places", "routes"):
            km = re.search(rf'"{key}"\s*:\s*\[', raw_json)
            if not km:
                continue
            arr: list[dict[str, Any]] = []
            pos = km.end()
            n = len(raw_json)
            while pos < n:
                while pos < n and raw_json[pos] in " \t\r\n,":
                    pos += 1
                if pos >= n or raw_json[pos] == "]":
                    break
                if raw_json[pos] != "{":
                    break
                try:
                    obj, next_pos = decoder.raw_decode(raw_json, pos)
                    if isinstance(obj, dict):
                        arr.append(obj)
                    pos = next_pos
                except json.JSONDecodeError:
                    break
            out[key] = arr
        return out

    def _extract_rag_geo_map(
        self,
        question: str,
        answer_text: str,
        citations: list[dict[str, Any]],
        doc_map: dict[str, dict[str, Any]],
        map_reason: str = "",
        docs_inventory: list[str] | None = None,
    ) -> dict[str, Any] | None:
        """Extract DH spatio-temporal places, figures, story evolution, translations, interpretations & citations."""
        citations_by_rank = {int(c.get("rank") or (idx + 1)): c for idx, c in enumerate(citations)}
        cite_lines: list[str] = []
        for idx, c in enumerate(citations[:12]):
            rk = c.get("rank", idx + 1)
            zh_s = str(c.get("zh_excerpt") or c.get("excerpt") or "").strip()[:140]
            orig_s = str(c.get("orig_excerpt") or "").strip()[:90]
            bi_line = f"{zh_s}" + (f" [原文:{orig_s}]" if orig_s and orig_s != zh_s else "")
            cite_lines.append(f"[#{rk}] 《{c.get('filename', '')}》p.{c.get('page_number', 1)}: {bi_line}")
        cite_brief = "\n".join(cite_lines)

        det_hits = geo_service.scan_text_mentions(
            f"{answer_text[:3400]}\n" + "\n".join(
                f"{c.get('zh_excerpt', '')} {c.get('orig_excerpt', '')} {c.get('excerpt', '')}" for c in citations[:14]
            ),
            max_hits=16,
        )
        det_names = "、".join(h["matched_name"] for h in det_hits) or "暂无预设词典命中"
        inv_block = ("\n馆藏参考：" + " ; ".join(docs_inventory[:14])) if docs_inventory else ""

        prompt = (
            "从下列研究问答与依据中提取**数字人文时空地理节点与传播路径**，严格只输出一个 JSON 对象：\n"
            '{"title":"时空图谱标题","summary":"2句概括故事流转、演绎与多语种传译格局",'
            '"places":[{"id":"p1","name":"地名","modern_query":"省市国家精确全称",'
            '"dimension":"origin|narrative|evolution|translation|cultural",'
            '"year":1902,"time_label":"1902年","figures":["人物/译者"],'
            '"event_summary":"短标题(<=22字)","interpretation":"说明该地与故事流转/演绎/传译依据(<=75字)",'
            '"evidence_ranks":[1],"lat":36.64,"lng":117.96}],'
            '"routes":[{"from_id":"p1","to_id":"p2","order":1,"time_label":"1902年","actor":"译者/人物","work":"文献名",'
            '"route_type":"narrative|evolution|translation|cultural","label":"关系(<=16字)",'
            '"interpretation":"说明传播或演绎关联(<=65字)","evidence_ranks":[1]}]}\n'
            "dimension说明: origin=原典发源, narrative=故事发生/人物行迹, evolution=母题演绎/改编, translation=出版传译, cultural=文化传播。\n"
            f"问题：{question}\n"
            f"参考地名：{det_names}\n"
            f"回答核心摘要：\n{answer_text[:1700]}\n\n"
            f"依据片段：\n{cite_brief[:2200]}{inv_block[:600]}"
        )
        raw_places: list[dict[str, Any]] = []
        raw_routes: list[dict[str, Any]] = []
        title = "知识库数字人文时空传播图谱"
        summary = ""
        try:
            raw = self._chat_completion(
                [
                    {"role": "system", "content": "只输出严格合法的单 JSON 对象，用作数字人文时空地理、故事演绎、出版传译与依据抽取。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=1600,
                task_type="general",
                json_mode=True,
                max_user_chars_override=6500,
            )
            data = self._parse_geo_json_tolerant(raw)
            if isinstance(data, dict) and (data.get("places") or data.get("routes")):
                title = str(data.get("title") or title)
                summary = str(data.get("summary") or "")
                if isinstance(data.get("places"), list):
                    raw_places = [x for x in data["places"] if isinstance(x, dict)]
                if isinstance(data.get("routes"), list):
                    raw_routes = [x for x in data["routes"] if isinstance(x, dict)]
        except Exception as exc:
            logger.warning("RAG geo extraction LLM fallback: %s", exc)

        existing_names = {str(p.get("name") or "").strip().lower() for p in raw_places}
        for dh in det_hits:
            mname = dh["matched_name"]
            if mname.lower() not in existing_names and dh["modern_name"].lower() not in existing_names:
                raw_places.append(
                    {
                        "id": f"g{len(raw_places) + 1}",
                        "name": mname,
                        "modern_query": dh["modern_name"],
                        "category": dh.get("admin_level") or "地名",
                        "stage_type": "mention",
                        "dimension": "narrative",
                        "event_summary": f"检索依据中出现“{mname}”",
                        "interpretation": f"检索命中的双语片段出现地理标识“{mname}”（今{dh['modern_name']}），建议结合关联引文核验具体语境。",
                        "lat": dh["lat"],
                        "lng": dh["lng"],
                    }
                )

        return self._build_geo_map_from_candidates(
            title=title,
            summary=summary,
            raw_places=raw_places,
            raw_routes=raw_routes,
            citations_by_rank=citations_by_rank,
            fallback_items=citations,
            doc_map=doc_map,
        )

    def get_or_extract_document_geo_map(
        self,
        doc_id: str,
        force: bool = False,
        owner_id: str | None = None,
    ) -> dict[str, Any]:
        """Return cached or freshly extracted DH spatio-temporal geo-map data for a single document."""
        doc = db.get_document(doc_id, owner_id=owner_id)
        if not doc:
            raise ValueError("文档不存在")

        if not force:
            cached = db.get_document_geo_map(doc_id)
            if cached and cached.get("points") is not None and any(
                isinstance(pt, dict) and "dimension" in pt and "evidences" in pt for pt in (cached.get("points") or [])
            ):
                return cached

        pages = db.get_document_pages_with_blocks(doc_id)
        doc_map = {doc_id: doc}
        block_citations: list[dict[str, Any]] = []
        scored_pages: list[tuple[int, int, str]] = []
        det_place_candidates: dict[str, dict[str, Any]] = {}
        doc_year = self._parse_year_int(None, doc.get("filename", ""))
        dh_keywords = ("译", "版", "出版", "刊", "序", "改编", "演绎", "流变", "故事", "行至", "游", "归", "居", "出身", "太守", "县", "州")

        for p in pages:
            pidx = int(p.get("page_index") or 0)
            p_lines: list[str] = []
            page_score = 3 if pidx < 3 else 0
            for b in p.get("blocks", []):
                zh = (b.get("translated_content") or "").strip()
                orig = (b.get("edited_content") or b.get("content") or "").strip()
                txt = zh or orig
                if not txt:
                    continue
                p_lines.append(txt[:320])
                hits = geo_service.scan_text_mentions(f"{zh}\n{orig}", max_hits=6)
                page_score += len(hits) * 4 + sum(1 for kw in dh_keywords if kw in txt)
                for h in hits:
                    mod_key = h["modern_name"]
                    if mod_key not in det_place_candidates:
                        blk_yr = self._parse_year_int(None, txt) or doc_year
                        c_rank = len(block_citations) + 1
                        block_citations.append(
                            {
                                "rank": c_rank,
                                "document_id": doc_id,
                                "filename": doc["filename"],
                                "page_index": pidx,
                                "page_number": pidx + 1,
                                "block_id": b["id"],
                                "zh_excerpt": (zh or orig)[:220],
                                "orig_excerpt": orig[:180] if orig and orig != zh else "",
                                "excerpt": txt[:180],
                            }
                        )
                        det_place_candidates[mod_key] = {
                            "id": f"d{len(det_place_candidates) + 1}",
                            "name": h["matched_name"],
                            "modern_query": h["modern_name"],
                            "category": h.get("admin_level") or "地名",
                            "stage_type": "mention",
                            "dimension": "narrative",
                            "year": blk_yr,
                            "time_label": f"{blk_yr}年" if blk_yr else "",
                            "event_summary": txt[:80],
                            "interpretation": f"第 {pidx + 1} 页正文提及“{h['matched_name']}”（今{h['modern_name']}）：{txt[:110]}",
                            "lat": h["lat"],
                            "lng": h["lng"],
                            "evidence_ranks": [c_rank],
                        }
            if p_lines:
                digest_line = f"[第 {pidx + 1} 页] " + " ".join(p_lines)[:440]
                scored_pages.append((page_score, pidx, digest_line))

        # Keep opening pages + highest-scoring interior narrative/translation pages up to 34 pages
        opening = [row for row in scored_pages if row[1] < 3]
        interior = sorted([row for row in scored_pages if row[1] >= 3], key=lambda x: (-x[0], x[1]))[:31]
        selected_pages = sorted([*opening, *interior], key=lambda x: x[1])
        page_digests = [row[2] for row in selected_pages]

        llm_places: list[dict[str, Any]] = []
        llm_routes: list[dict[str, Any]] = []
        title = f"《{doc['filename']}》数字人文时空传播图谱"
        summary = ""
        if page_digests:
            digest_text = "\n".join(page_digests)[:9200]
            prompt = (
                "请对以下单篇文献的全卷翻译与高密度正文页进行深度数字人文时空解析，提取**故事发生地、人物行迹流转、母题/情节演绎、出版传译地与文化交流坐标**，"
                "严格只输出一个 JSON 对象：\n"
                "{\n"
                '  "title": "本文档数字人文时空传播图",\n'
                '  "summary": "2句概述本文档的故事地理流转、译本出版脉络及时间跨度",\n'
                '  "places": [\n'
                '    {"id": "p1", "name": "地名", "modern_query": "省市国家精确全称", '
                '"dimension": "origin|narrative|evolution|translation|cultural", "stage_type": "origin|translation|diffusion|mention", '
                '"year": 1922, "time_label": "1922年", "figures": ["人物或译者"], "category": "故事发生地|出版传译地|文化地标", '
                '"page_number": 1, "event_summary": "核心事件短标题(<=30字)", '
                '"interpretation": "结合该页文本依据详细解释此地与人物、故事情节、母题变体或译介出版的关系(<=110字)", "lat": 39.9, "lng": 116.4}\n'
                "  ],\n"
                '  "routes": [{"from_id": "p1", "to_id": "p2", "order": 1, "time_label": "1922年", "actor": "人物/译者", '
                '"route_type": "narrative|evolution|translation|cultural", "label": "简短路径关系", '
                '"interpretation": "说明两地之间的故事流转、版本演绎或传译动因(<=95字)"}]\n'
                "}\n"
                "若文档中无任何明确地理地名，places 返回 []。\n\n"
                f"文档名称：《{doc['filename']}》\n"
                f"全卷精选页面摘要（含译文与题跋）：\n{digest_text}"
            )
            try:
                raw = self._chat_completion(
                    [
                        {"role": "system", "content": "只输出严格合法的单 JSON 对象，用作单文档数字人文时空地名、故事流转与传播路径抽取。"},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.1,
                    max_tokens=1800,
                    task_type="general",
                    json_mode=True,
                    max_user_chars_override=6500,
                )
                data = self._parse_geo_json_tolerant(raw)
                if isinstance(data, dict) and (data.get("places") or data.get("routes")):
                    if True:
                        summary = str(data.get("summary") or "")
                        if isinstance(data.get("places"), list):
                            for pl in data["places"]:
                                if not isinstance(pl, dict):
                                    continue
                                pnum = max(1, int(pl.get("page_number") or 1))
                                pidx = min(max(0, len(pages) - 1), pnum - 1) if pages else 0
                                target_blk = ""
                                target_zh = str(pl.get("interpretation") or pl.get("event_summary") or "")
                                target_orig = ""
                                if pages and pidx < len(pages):
                                    for b in pages[pidx].get("blocks", []):
                                        b_zh = (b.get("translated_content") or "").strip()
                                        b_orig = (b.get("edited_content") or b.get("content") or "").strip()
                                        btxt = b_zh or b_orig
                                        if not btxt:
                                            continue
                                        if str(pl.get("name") or "").lower() in f"{b_zh}\n{b_orig}".lower() or not target_blk:
                                            target_blk = b["id"]
                                            if str(pl.get("name") or "").lower() in f"{b_zh}\n{b_orig}".lower():
                                                target_zh = (b_zh or b_orig)[:220]
                                                target_orig = b_orig[:180] if b_orig and b_orig != b_zh else ""
                                                break
                                c_rank = len(block_citations) + 1
                                block_citations.append(
                                    {
                                        "rank": c_rank,
                                        "document_id": doc_id,
                                        "filename": doc["filename"],
                                        "page_index": pidx,
                                        "page_number": pidx + 1,
                                        "block_id": target_blk,
                                        "zh_excerpt": target_zh[:220],
                                        "orig_excerpt": target_orig,
                                        "excerpt": target_zh[:180],
                                    }
                                )
                                llm_places.append({**pl, "evidence_ranks": [c_rank]})
                        if isinstance(data.get("routes"), list):
                            llm_routes = [r for r in data["routes"] if isinstance(r, dict)]
            except Exception as exc:
                logger.debug("Single-doc LLM geo extraction fallback (%s): %s", doc_id, exc)

        # Prefer rich LLM places first so curated dimension/interpretation/routes stay intact, then fill deterministic gaps
        combined_places = list(llm_places)
        seen_low = {str(p.get("name") or "").strip().lower() for p in combined_places}
        for dp in det_place_candidates.values():
            dn = str(dp.get("name") or "").strip().lower()
            if dn and dn not in seen_low:
                seen_low.add(dn)
                combined_places.append(dp)

        citations_by_rank = {c["rank"]: c for c in block_citations}
        built = self._build_geo_map_from_candidates(
            title=title,
            summary=summary,
            raw_places=combined_places,
            raw_routes=llm_routes,
            citations_by_rank=citations_by_rank,
            fallback_items=block_citations,
            doc_map=doc_map,
        )
        final_map = built or {
            "title": title,
            "summary": "暂未在本文档中识别到可定位的明确地名或地理区域。",
            "timeline_span": "",
            "key_figures": [],
            "points": [],
            "routes": [],
        }
        return db.save_document_geo_map(doc_id, final_map)

    def get_or_build_library_geo_atlas(
        self,
        owner_id: str,
        force: bool = False,
    ) -> dict[str, Any]:
        """Build or return a user-scoped DH global atlas scanning full translations, colophons, story evolution & cultural routes."""
        if not force:
            cached = db.get_library_geo_atlas(owner_id)
            if cached and cached.get("points") is not None and any(
                isinstance(pt, dict) and "dimension" in pt and "evidences" in pt for pt in (cached.get("points") or [])
            ):
                return cached

        docs, blocks = db.query_rag_corpus(None, owner_id=owner_id)
        if not docs:
            empty_atlas = {
                "title": "个人图书馆数字人文时空传播图谱",
                "summary": "个人图书馆暂无已完成解析的文献，上传并解析后可自动构建故事流转、母题演绎与跨语种译介传播图谱。",
                "timeline_span": "",
                "key_figures": [],
                "points": [],
                "routes": [],
            }
            return db.save_library_geo_atlas(owner_id, empty_atlas)

        from app.services.language_detector import get_language_meta

        doc_map = {d["id"]: d for d in docs}
        blocks_by_doc: dict[str, list[dict[str, Any]]] = {}
        for b in blocks:
            blocks_by_doc.setdefault(b["document_id"], []).append(b)

        inventory_lines: list[str] = []
        fallback_citations: list[dict[str, Any]] = []
        det_candidates: dict[str, dict[str, Any]] = {}
        narrative_cues = ("故事", "太守", "秀才", "道士", "女子", "县", "州", "村", "行至", "归", "改写", "演绎", "变体", "母题", "流变", "译", "序", "版")

        for d in docs:
            did = d["id"]
            fname = d["filename"]
            pcode = d.get("primary_language") or ""
            lang_name = get_language_meta(pcode)[0] if pcode else "多语种"
            country = (d.get("country") or "").strip()
            yr = self._parse_year_int(None, fname)
            dsum = (d.get("doc_summary") or "").strip()
            all_doc_blocks = blocks_by_doc.get(did, [])

            # Opening/colophon blocks + single-pass full-doc text scan (250x faster than scanning 45k blocks one-by-one)
            open_blocks = [b for b in all_doc_blocks if int(b.get("page_index") or 0) <= 2][:6] or all_doc_blocks[:4]
            open_txt = " ".join(
                (b.get("translated_content") or b.get("edited_content") or b.get("content") or "").strip()[:140]
                for b in open_blocks
            )
            # Sample up to 60 evenly distributed blocks per doc so whole translation is covered cleanly
            step = max(1, len(all_doc_blocks) // 60)
            sampled_blocks = all_doc_blocks[::step]
            doc_text_blob = f"{fname} {country} {dsum} {open_txt}\n" + "\n".join(
                f"{(b.get('translated_content') or '')[:220]} {(b.get('edited_content') or b.get('content') or '')[:140]}"
                for b in sampled_blocks
            )
            doc_hits = geo_service.scan_text_mentions(doc_text_blob, max_hits=8)

            # Map each found gazetteer place to its first concrete interior/opening block in that doc
            doc_hits_map: dict[str, tuple[dict[str, Any], dict[str, Any], str, str]] = {}
            matched_interior_blocks: list[tuple[int, dict[str, Any], list[dict[str, Any]], str, str]] = []
            for h in doc_hits:
                m_low = h["matched_name"].lower()
                found_blk = open_blocks[0] if open_blocks else {}
                found_zh = open_txt
                found_orig = ""
                for b in sampled_blocks:
                    bz = (b.get("translated_content") or "").strip()
                    bo = (b.get("edited_content") or b.get("content") or "").strip()
                    if m_low in f"{bz}\n{bo}".lower():
                        found_blk = b
                        found_zh = bz or bo
                        found_orig = bo if bo != bz else ""
                        break
                mk = h["modern_name"]
                if mk not in doc_hits_map:
                    doc_hits_map[mk] = (h, found_blk, found_zh, found_orig)
                    if int(found_blk.get("page_index") or 0) >= 2:
                        matched_interior_blocks.append((int(found_blk.get("page_index") or 0), found_blk, [h], found_zh, found_orig))

            # Primary opening/metadata citation
            first_blk = open_blocks[0] if open_blocks else {}
            first_orig = (first_blk.get("edited_content") or first_blk.get("content") or "").strip()
            meta_rank = len(fallback_citations) + 1
            fallback_citations.append(
                {
                    "rank": meta_rank,
                    "document_id": did,
                    "filename": fname,
                    "page_index": int(first_blk.get("page_index") or 0),
                    "page_number": int(first_blk.get("page_index") or 0) + 1,
                    "block_id": str(first_blk.get("id") or ""),
                    "zh_excerpt": (dsum or open_txt)[:220],
                    "orig_excerpt": first_orig[:180] if first_orig and first_orig != open_txt else "",
                    "excerpt": (dsum or open_txt)[:180],
                }
            )

            # Up to 2 interior story/translation clue citations per document
            interior_clue_strs: list[str] = []
            for pidx_i, iblk, ihits, i_zh, i_orig in matched_interior_blocks[:2]:
                clue_rank = len(fallback_citations) + 1
                fallback_citations.append(
                    {
                        "rank": clue_rank,
                        "document_id": did,
                        "filename": fname,
                        "page_index": pidx_i,
                        "page_number": pidx_i + 1,
                        "block_id": str(iblk.get("id") or ""),
                        "zh_excerpt": i_zh[:220],
                        "orig_excerpt": i_orig[:180] if i_orig and i_orig != i_zh else "",
                        "excerpt": i_zh[:180],
                    }
                )
                hit_lbl = "/".join(h["matched_name"] for h in ihits[:3])
                interior_clue_strs.append(f"[线索#{clue_rank}|p{pidx_i + 1}|{hit_lbl}] {i_zh[:65]}")

                for h in ihits:
                    mk = h["modern_name"]
                    if mk not in det_candidates:
                        det_candidates[mk] = {
                            "id": f"lib{len(det_candidates) + 1}",
                            "name": h["matched_name"],
                            "modern_query": mk,
                            "category": h.get("admin_level") or "地名",
                            "stage_type": "mention",
                            "dimension": "narrative",
                            "year": yr,
                            "time_label": f"{yr}年" if yr else "",
                            "event_summary": f"《{fname}》p.{pidx_i + 1}叙及{h['matched_name']}",
                            "interpretation": f"见于《{fname}》（{lang_name}）第 {pidx_i + 1} 页翻译文本：{i_zh[:120]}",
                            "lat": h["lat"],
                            "lng": h["lng"],
                            "evidence_ranks": [clue_rank, meta_rank],
                        }

            # Ensure metadata places also get deterministic fallback candidates
            for mk, (h, hblk, h_zh, _h_orig) in list(doc_hits_map.items())[:5]:
                if mk not in det_candidates:
                    det_candidates[mk] = {
                        "id": f"lib{len(det_candidates) + 1}",
                        "name": h["matched_name"],
                        "modern_query": mk,
                        "category": h.get("admin_level") or "地名",
                        "stage_type": "translation" if lang_name not in ("中文", "未知语种") else "origin",
                        "dimension": "translation" if lang_name not in ("中文", "未知语种") else "origin",
                        "year": yr,
                        "time_label": f"{yr}年" if yr else "",
                        "event_summary": f"《{fname}》({lang_name})涉及{h['matched_name']}",
                        "interpretation": f"《{fname}》（{lang_name}，{country or '跨国文献'}）提及地标“{h['matched_name']}”，反映跨语种译介或地理叙事线索。",
                        "lat": h["lat"],
                        "lng": h["lng"],
                        "evidence_ranks": [meta_rank],
                    }

            place_str = "、".join(v[0]["matched_name"] for v in list(doc_hits_map.values())[:5])
            yr_str = f"{yr}" if yr else "未知"
            clue_part = ("|" + ";".join(interior_clue_strs)) if interior_clue_strs else ""
            inventory_lines.append(
                f"[#{meta_rank}]《{fname[:36]}》|{lang_name}|{country or '-'}|{yr_str}|地名:{place_str or '-'}{(f'|摘:{(dsum or open_txt)[:55]}') if (dsum or open_txt) else ''}{clue_part}"
            )

        # Diversify sampled inventory lines across languages & chronological order so LLM sees the full library span
        inv_sorted = sorted(inventory_lines, key=lambda ln: ln)
        inv_step = max(1, len(inv_sorted) // 36)
        inv_prompt_text = "\n".join(inv_sorted[::inv_step][:36])[:4800]
        prompt = (
            f"基于用户图书馆 {len(docs)} 篇跨语种文献（节选代表书目与译文内页线索），构建**数字人文全局时空传播图谱**，"
            "严格只输出一个 JSON 对象：\n"
            '{"title":"知识库数字人文全局时空传播图谱","summary":"2句概括原典发源、故事流转、母题演绎与跨语种传译格局",'
            '"places":[{"id":"p1","name":"地名","modern_query":"省市国家精确全称",'
            '"dimension":"origin|narrative|evolution|translation|cultural",'
            '"year":1679,"time_label":"1679年","figures":["作者/译者/人物"],'
            '"event_summary":"核心事件(<=24字)","interpretation":"说明原典创作、故事流转、母题演绎或译介出版依据(<=75字)",'
            '"evidence_ranks":[1],"lat":36.64,"lng":117.96}],'
            '"routes":[{"from_id":"p1","to_id":"p2","order":1,"time_label":"1902年","actor":"译者/人物","work":"文献名",'
            '"route_type":"narrative|evolution|translation|cultural","label":"关系(<=16字)",'
            '"interpretation":"说明传播或演绎演变依据(<=65字)","evidence_ranks":[1]}]}\n'
            "要求：精选 10~15 个覆盖 origin(原典)/narrative(故事流转)/evolution(故事演绎)/translation(出版传译)/cultural(文化传播) 的典型节点，并用 routes 串起先后演进路径。\n\n"
            f"馆藏时空线索：\n{inv_prompt_text}"
        )
        raw_places: list[dict[str, Any]] = []
        raw_routes: list[dict[str, Any]] = []
        title = "知识库数字人文全局时空传播图谱"
        summary = ""
        try:
            raw = self._chat_completion(
                [
                    {"role": "system", "content": "只输出严格合法的单 JSON 对象，用作全库数字人文时空地理、故事流转、母题演绎与出版传译图谱构建。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.15,
                max_tokens=1750,
                task_type="general",
                json_mode=True,
                max_user_chars_override=6500,
            )
            data = self._parse_geo_json_tolerant(raw)
            if isinstance(data, dict) and (data.get("places") or data.get("routes")):
                title = str(data.get("title") or title)
                summary = str(data.get("summary") or "")
                if isinstance(data.get("places"), list):
                    raw_places = [x for x in data["places"] if isinstance(x, dict)]
                if isinstance(data.get("routes"), list):
                    raw_routes = [x for x in data["routes"] if isinstance(x, dict)]
        except Exception as exc:
            logger.warning("Library geo-atlas LLM synthesis fallback: %s", exc)

        # Merge deterministic interior & metadata hits for broad coverage
        existing_low = {str(p.get("name") or "").strip().lower() for p in raw_places}
        for cand in list(det_candidates.values())[:16]:
            cname = str(cand.get("name") or "").strip().lower()
            if cname and cname not in existing_low and len(raw_places) < 26:
                existing_low.add(cname)
                raw_places.append(cand)

        citations_by_rank = {c["rank"]: c for c in fallback_citations}
        built = self._build_geo_map_from_candidates(
            title=title,
            summary=summary,
            raw_places=raw_places,
            raw_routes=raw_routes,
            citations_by_rank=citations_by_rank,
            fallback_items=fallback_citations,
            doc_map=doc_map,
        )
        final_atlas = built or {
            "title": title,
            "summary": "暂未从馆藏文献中提取到可定位的地理节点。",
            "timeline_span": "",
            "key_figures": [],
            "points": [],
            "routes": [],
        }
        return db.save_library_geo_atlas(owner_id, final_atlas)

    @staticmethod
    def _score_rag_entries(
        entries: list[dict[str, Any]],
        weighted_terms: dict[str, tuple[float, bool]],
        idf_map: dict[str, float],
        avg_len: float,
    ) -> list[tuple[float, float, list[str], dict[str, Any]]]:
        """Compute BM25-like relevance scores and calibrated similarity percentages over entries."""
        term_list = list(weighted_terms.items())
        max_possible_weight = max(1.0, sum(w * min(3.5, idf_map.get(t, 1.0)) for t, (w, _) in term_list[:14]))
        scored: list[tuple[float, float, list[str], dict[str, Any]]] = []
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
                idf_v = idf_map.get(term, 1.0)
                term_contrib = (base_w * idf_v * tf) / dl_norm
                if term in m_hay:
                    term_contrib += 1.4 * idf_v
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
        return scored

    def stream_global_rag(
        self,
        question: str,
        session_id: str = "",
        scope_mode: str = "all",
        document_ids: list[str] | None = None,
        attachments: list[dict[str, Any]] | None = None,
        rag_overrides: dict[str, Any] | None = None,
        owner_id: str = "",
    ) -> Iterator[str]:
        """Agentic cross-lingual multi-round RAG with memory, attachments, image retrieval, and conditional KG."""
        q = (question or "").strip()
        att_list = attachments or []
        if not q and not att_list:
            yield f"data: {json.dumps({'type': 'error', 'message': '请输入提问内容或上传图片/文档附件'}, ensure_ascii=False)}\n\n"
            return

        t_start = time.perf_counter()
        cfg = db.get_rag_settings(user_id=owner_id or None)
        if rag_overrides:
            for k, v in rag_overrides.items():
                if v is not None and k in cfg:
                    cfg[k] = v

        top_k = max(4, min(60, int(cfg.get("top_k", 24))))
        max_per_doc = max(1, min(12, int(cfg.get("max_per_doc", 3))))
        min_sim = max(0.0, min(0.95, float(cfg.get("min_similarity", 0.08))))
        max_tokens = max(512, min(16384, int(cfg.get("max_tokens", 6144))))
        temperature = max(0.0, min(1.5, float(cfg.get("temperature", 0.25))))
        detail_level = str(cfg.get("detail_level", "comprehensive"))
        cross_lingual_expand = bool(cfg.get("cross_lingual_expand", True))
        include_bilingual = bool(cfg.get("include_bilingual_evidence", True))
        show_process = bool(cfg.get("show_evidence_process", True))
        agent_multi_round = bool(cfg.get("agent_multi_round", True))
        enable_memory = bool(cfg.get("enable_memory", True))
        memory_turns = max(0, min(20, int(cfg.get("memory_turns", 6))))
        include_images = bool(cfg.get("include_images", True))
        use_graph_rag = bool(cfg.get("use_graph_rag", True))
        kg_mode = str(cfg.get("kg_mode", "auto"))
        map_mode = str(cfg.get("map_mode", "auto"))

        target_ids = document_ids if (scope_mode in ("selected", "current") and document_ids) else None
        docs, blocks = db.query_rag_corpus(target_ids, owner_id=owner_id or None)
        if not docs:
            yield f"data: {json.dumps({'type': 'error', 'message': '您的个人图书馆暂无已解析文档，请先上传或调整筛选范围'}, ensure_ascii=False)}\n\n"
            return

        # Resolve or create conversation session & load conversation memory BEFORE saving user turn
        sid = (session_id or "").strip()
        if not sid:
            sid = str(uuid.uuid4())
            session_obj = db.create_rag_session(
                sid, title=(q or "附件分析对话")[:42], scope_mode=scope_mode, document_ids=document_ids, owner_id=owner_id
            )
        else:
            session_obj = db.get_rag_session(sid, owner_id=owner_id or None) or db.create_rag_session(
                sid, title=(q or "附件分析对话")[:42], scope_mode=scope_mode, document_ids=document_ids, owner_id=owner_id
            )
        yield f"data: {json.dumps({'type': 'session', 'session': session_obj}, ensure_ascii=False)}\n\n"

        prior_history = (
            db.list_rag_messages(session_id=sid, limit=60, owner_id=owner_id or None)
            if (enable_memory and memory_turns > 0)
            else []
        )
        recent_history = [m for m in prior_history if (m.get("content") or "").strip()][-(memory_turns * 2) :]
        memory_summary_lines: list[str] = []
        for hm in recent_history[-6:]:
            role_lbl = "用户" if hm.get("role") == "user" else "助手"
            memory_summary_lines.append(f"- {role_lbl}：{str(hm.get('content') or '')[:180]}")
        memory_summary = "\n".join(memory_summary_lines)

        doc_map = {d["id"]: d for d in docs}
        resolved_ids = [d["id"] for d in docs]
        db.add_rag_message(
            str(uuid.uuid4()),
            "user",
            q,
            scope_mode,
            resolved_ids,
            [],
            "",
            session_id=sid,
            attachments=att_list,
            owner_id=owner_id,
        )

        # Build attachment context & enriched query text for retrieval
        att_blocks: list[str] = []
        att_search_parts: list[str] = []
        for idx_a, att in enumerate(att_list, 1):
            fname = str(att.get("filename") or f"附件{idx_a}")
            kind_lbl = "上传图片" if att.get("kind") == "image" else "上传文档"
            ext_txt = str(att.get("extracted_text") or "").strip()
            tr_txt = str(att.get("translated_text") or "").strip()
            if ext_txt or tr_txt:
                body_a = f"中文译文：{tr_txt[:1500]}\n原文：{ext_txt[:1800]}" if (tr_txt and ext_txt and tr_txt != ext_txt) else (tr_txt or ext_txt)[:2400]
                att_blocks.append(f"[用户{kind_lbl} #{idx_a}：《{fname}》]\n{body_a}")
                att_search_parts.append(f"{fname} {tr_txt[:500]} {ext_txt[:500]}")
            else:
                att_blocks.append(f"[用户{kind_lbl} #{idx_a}：《{fname}》（暂无提取文字）]")
                att_search_parts.append(fname)

        enriched_query = q if not att_search_parts else f"{q}\n" + "\n".join(att_search_parts)

        from app.services.language_detector import get_language_meta

        doc_meta_text: dict[str, str] = {}
        doc_lang_label: dict[str, str] = {}
        lang_counts: dict[str, int] = {}
        for d in docs:
            pcode = d.get("primary_language") or ""
            lang_label = get_language_meta(pcode)[0] if pcode else "未知语种"
            doc_lang_label[d["id"]] = lang_label
            lang_counts[lang_label] = lang_counts.get(lang_label, 0) + 1
            meta_s = " / ".join(
                x for x in [d.get("filename", ""), lang_label, d.get("country", ""), d.get("category", ""), d.get("notes", "")] if x
            )
            doc_meta_text[d["id"]] = meta_s.lower()

        agent_steps: list[dict[str, Any]] = []

        # === Agent Step 1: Problem Parsing, Memory Resolution, KG Decision & Cross-lingual Strategy ===
        step1_t0 = time.perf_counter()
        mem_badge = f"已记忆 {len(recent_history) // 2} 轮对话" if (enable_memory and recent_history) else ("记忆开启(新会话)" if enable_memory else "无记忆模式")
        step1_running = {
            "step": "plan",
            "title": "问题解析与任务规划",
            "status": "running",
            "thought": f"正在分析问题意图（{mem_badge}）、拆解研究维度，并评估是否构建知识图谱及多语种检索词...",
        }
        yield f"data: {json.dumps({'type': 'agent_step', 'step': step1_running}, ensure_ascii=False)}\n\n"

        base_strong, base_bigrams, base_chars = self._tokenize_multilingual(enriched_query[:800])
        plan = self._agent_plan_query(
            q,
            doc_count=len(docs),
            lang_counts=lang_counts,
            cross_lingual_expand=cross_lingual_expand,
            memory_summary=memory_summary,
            kg_mode=kg_mode,
            map_mode=map_mode,
        )
        cross_map: dict[str, list[str]] = plan.get("cross_lingual_terms") or {}
        sub_queries: list[dict[str, Any]] = plan.get("sub_queries") or []
        should_render_kg = bool(plan.get("needs_kg", False)) and kg_mode != "off"
        kg_reason = str(plan.get("kg_reason") or "")
        planned_map = bool(plan.get("needs_map", False))
        map_reason = str(plan.get("map_reason") or "")

        weighted_terms: dict[str, tuple[float, bool]] = {}
        for t in base_strong:
            weighted_terms[t] = (3.2, True)
        for t in base_bigrams:
            weighted_terms.setdefault(t, (1.8, True))
        for sq in sub_queries:
            for kw in sq.get("keywords") or []:
                if len(kw) >= 2:
                    weighted_terms.setdefault(kw, (2.5, True))
        for terms_list in cross_map.values():
            for t in terms_list:
                if len(t) >= 2:
                    weighted_terms.setdefault(t, (2.2, False))
                elif re.match(r"^[\u4e00-\u9fff]$", t):
                    weighted_terms.setdefault(t, (0.9, False))
        for ch in base_chars:
            weighted_terms.setdefault(ch, (0.6, False))

        kg_badge = "将构建知识图谱" if should_render_kg else "纯图文报告模式"
        step1_done = {
            "step": "plan",
            "title": "问题解析与任务规划",
            "status": "done",
            "duration_ms": round((time.perf_counter() - step1_t0) * 1000),
            "intent": plan.get("intent", ""),
            "thought": f"{plan.get('thinking', '')}（图谱评估：{kg_reason}）".strip(),
            "sub_queries": [sq["title"] for sq in sub_queries],
            "badges": [f"子任务 {len(sub_queries)} 项", mem_badge, kg_badge],
        }
        agent_steps.append(step1_done)
        yield f"data: {json.dumps({'type': 'agent_step', 'step': step1_done}, ensure_ascii=False)}\n\n"

        # === Agent Step 1.5: Ontology-Guided GraphRAG Multi-Hop Subgraph Retrieval ===
        from app.services.kg_service import kg_service

        graph_rag_res: dict[str, Any] = {
            "hit": False,
            "nodes": [],
            "edges": [],
            "triple_lines": [],
            "expansion_terms": [],
            "boost_blocks": {},
            "subgraph": None,
        }
        active_ontology = kg_service.get_or_build_ontology(owner_id or "", force_llm_expand=False) if owner_id else None
        if use_graph_rag and owner_id:
            gr_t0 = time.perf_counter()
            gr_running = {
                "step": "graphrag",
                "title": "本体知识图谱多跳检索 (GraphRAG)",
                "status": "running",
                "thought": "正在基于领域本体遍历个人图书馆知识图谱，执行 1~2 跳实体邻域扩展与语义三元组召回...",
            }
            yield f"data: {json.dumps({'type': 'agent_step', 'step': gr_running}, ensure_ascii=False)}\n\n"
            try:
                graph_rag_res = kg_service.query_graph_rag_subgraph(
                    owner_id=owner_id,
                    question=enriched_query,
                    query_terms=list(weighted_terms.keys()),
                    allowed_doc_ids=resolved_ids if target_ids is not None else None,
                    max_hops=2,
                )
            except Exception as exc:
                logger.warning("GraphRAG subgraph lookup failed: %s", exc)
            for gterm in graph_rag_res.get("expansion_terms") or []:
                gl = str(gterm or "").strip().lower()
                if len(gl) >= 2:
                    weighted_terms.setdefault(gl, (2.1, False))
            gr_done = {
                "step": "graphrag",
                "title": "本体知识图谱多跳检索 (GraphRAG)",
                "status": "done",
                "duration_ms": round((time.perf_counter() - gr_t0) * 1000),
                "thought": (
                    f"命中图谱种子实体「{'、'.join(graph_rag_res.get('seed_labels', [])[:4])}」，"
                    f"完成 2 跳扩展并召回 {len(graph_rag_res.get('edges') or [])} 条知识三元组，将关联页块注入混合检索权重。"
                    if graph_rag_res.get("hit")
                    else "当前图谱中尚无高度重合的实体邻域，将继续执行跨语种全文深度检索。"
                ),
                "badges": (
                    [
                        f"种子 {len(graph_rag_res.get('seed_labels') or [])} 个",
                        f"三元组 {len(graph_rag_res.get('edges') or [])} 条",
                        f"扩展词 {len(graph_rag_res.get('expansion_terms') or [])} 个",
                    ]
                    if graph_rag_res.get("hit")
                    else ["全库正文检索兜底"]
                ),
            }
            agent_steps.append(gr_done)
            yield f"data: {json.dumps({'type': 'agent_step', 'step': gr_done}, ensure_ascii=False)}\n\n"

        # === Agent Step 2: Multi-Lingual Corpus Scan & Initial Retrieval ===
        step2_t0 = time.perf_counter()
        step2_running = {
            "step": "retrieve",
            "title": "跨语种全库并发召回",
            "status": "running",
            "thought": f"正在扫描 {len(docs)} 篇文献中的文本区块，执行跨语种 BM25+IDF 打分与文档多样性排序...",
        }
        yield f"data: {json.dumps({'type': 'agent_step', 'step': step2_running}, ensure_ascii=False)}\n\n"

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

        scored = self._score_rag_entries(entries, weighted_terms, idf_map, avg_len)
        boost_blocks: dict[str, float] = graph_rag_res.get("boost_blocks") or {}
        if boost_blocks:
            boosted_scored: list[tuple[float, float, list[str], dict[str, Any]]] = []
            for raw_sc, sim, m_terms, ent in scored:
                gb = float(boost_blocks.get(ent["block_id"], 0.0))
                if gb > 0:
                    new_raw = raw_sc + gb
                    new_sim = min(0.99, sim + min(0.28, gb * 0.05))
                    m_ext = list(dict.fromkeys([*m_terms, "GraphRAG实体"]))
                    boosted_scored.append((new_raw, new_sim, m_ext, ent))
                else:
                    boosted_scored.append((raw_sc, sim, m_terms, ent))
            boosted_scored.sort(key=lambda row: (-row[0], -row[1]))
            scored = boosted_scored
        filtered = [row for row in scored if row[1] >= min_sim]
        if not filtered and scored:
            filtered = scored[: min(8, top_k)]

        picked: list[dict[str, Any]] = []
        per_doc_cnt: dict[str, int] = {}
        seen_block_text: set[str] = set()
        round1_limit = top_k if not agent_multi_round else max(6, int(round(top_k * 0.78)))
        for raw_sc, sim, m_terms, ent in filtered:
            did = ent["document_id"]
            if per_doc_cnt.get(did, 0) >= max_per_doc:
                continue
            dedup_sig = (ent["zh"] or ent["orig"])[:80]
            if dedup_sig in seen_block_text:
                continue
            seen_block_text.add(dedup_sig)
            picked.append({**ent, "raw_score": round(raw_sc, 2), "similarity": sim, "matched_terms": m_terms, "round": 1})
            per_doc_cnt[did] = per_doc_cnt.get(did, 0) + 1
            if len(picked) >= round1_limit:
                break

        round1_langs: dict[str, int] = {}
        for item in picked:
            ln = item["language_name"]
            round1_langs[ln] = round1_langs.get(ln, 0) + 1

        step2_done = {
            "step": "retrieve",
            "title": "跨语种全库并发召回",
            "status": "done",
            "duration_ms": round((time.perf_counter() - step2_t0) * 1000),
            "thought": (
                f"首轮扫描 {len(docs)} 篇文献 / {len(entries)} 个有效文本块，初筛命中 {len(scored)} 条候选片段，"
                f"去重均衡后优选 {len(picked)} 条进入核验池（语种覆盖：{'、'.join(f'{k}×{v}' for k, v in round1_langs.items()) or '暂无'}）。"
            ),
            "badges": [f"扫描 {len(entries)} 块", f"候选 {len(scored)} 条", f"首轮优选 {len(picked)} 条"],
        }
        agent_steps.append(step2_done)
        yield f"data: {json.dumps({'type': 'agent_step', 'step': step2_done}, ensure_ascii=False)}\n\n"

        # === Agent Step 3: Evidence Reflection, Blind-Spot Detection & Round-2 Gap-Fill ===
        step3_t0 = time.perf_counter()
        step3_running = {
            "step": "reflect",
            "title": "证据核验与缺口补召回",
            "status": "running",
            "thought": "正在核验首轮召回片段对各子问题及不同语种文献的覆盖情况，识别检索盲区并补充关键证据...",
        }
        yield f"data: {json.dumps({'type': 'agent_step', 'step': step3_running}, ensure_ascii=False)}\n\n"

        second_round_added = 0
        under_langs = [
            ln for ln, cnt in lang_counts.items()
            if cnt >= 2 and round1_langs.get(ln, 0) == 0 and ln != "未知语种"
        ]
        # Identify sub-queries weakly represented in Round 1
        weak_sub_kws: set[str] = set()
        for sq in sub_queries:
            kws = [k for k in (sq.get("keywords") or []) if k]
            if not kws:
                continue
            hit_sq = sum(1 for item in picked if any(kw in item["hay"] for kw in kws))
            if hit_sq < 2:
                weak_sub_kws.update(kws)

        if agent_multi_round and len(picked) < top_k and filtered:
            # First prioritize hits from under-represented languages or weak sub-queries from unseen docs
            for pass_mode in ("gap_target", "diverse_fill"):
                if len(picked) >= top_k:
                    break
                for raw_sc, sim, m_terms, ent in filtered:
                    did = ent["document_id"]
                    if per_doc_cnt.get(did, 0) >= max_per_doc:
                        continue
                    dedup_sig = (ent["zh"] or ent["orig"])[:80]
                    if dedup_sig in seen_block_text:
                        continue
                    if pass_mode == "gap_target":
                        in_under_lang = ent["language_name"] in under_langs
                        hits_weak_sq = bool(weak_sub_kws) and any(kw in ent["hay"] for kw in weak_sub_kws)
                        if not (in_under_lang or hits_weak_sq):
                            continue
                    seen_block_text.add(dedup_sig)
                    picked.append({**ent, "raw_score": round(raw_sc, 2), "similarity": sim, "matched_terms": m_terms, "round": 2})
                    per_doc_cnt[did] = per_doc_cnt.get(did, 0) + 1
                    second_round_added += 1
                    if len(picked) >= top_k:
                        break

        if not picked and entries:
            seen_d: set[str] = set()
            for ent in entries:
                did = ent["document_id"]
                if did in seen_d:
                    continue
                seen_d.add(did)
                picked.append({**ent, "raw_score": 0.0, "similarity": 0.15, "matched_terms": [], "round": 1})
                if len(picked) >= min(top_k, 12):
                    break

        final_langs: dict[str, int] = {}
        bilingual_pairs = 0
        for item in picked:
            ln = item["language_name"]
            final_langs[ln] = final_langs.get(ln, 0) + 1
            if item["zh"] and item["orig"] and item["zh"] != item["orig"]:
                bilingual_pairs += 1

        matched_doc_ids = list(dict.fromkeys(item["document_id"] for item in picked))
        reflect_notes = [
            f"共核验锁定 {len(picked)} 条依据，跨 {len(matched_doc_ids)} 篇独立文献（含 {bilingual_pairs} 条双语对照原文）。",
            f"语种分布：{'、'.join(f'{k} {v}条' for k, v in final_langs.items())}。",
        ]
        if second_round_added > 0:
            reflect_notes.append(f"针对弱覆盖维度/语种执行了二轮定向补召回，新增 {second_round_added} 条补充证据。")
        if under_langs:
            still_missing = [ln for ln in under_langs if final_langs.get(ln, 0) == 0]
            if still_missing:
                reflect_notes.append(f"盲区提示：{'、'.join(still_missing)} 文献中未检索到与当前关键词高度匹配的片段，报告中将如实说明。")

        step3_done = {
            "step": "reflect",
            "title": "证据核验与缺口补召回",
            "status": "done",
            "duration_ms": round((time.perf_counter() - step3_t0) * 1000),
            "thought": " ".join(reflect_notes),
            "badges": [f"二轮补召回 +{second_round_added}", f"覆盖 {len(matched_doc_ids)} 篇文献", f"双语核对 {bilingual_pairs} 条"],
        }
        agent_steps.append(step3_done)
        yield f"data: {json.dumps({'type': 'agent_step', 'step': step3_done}, ensure_ascii=False)}\n\n"

        retrieval_ms = round((time.perf_counter() - t_start) * 1000)

        # Build structured evidence snippets & rich citations (held until AFTER answer streams!)
        context_lines: list[str] = []
        citations: list[dict[str, Any]] = []
        matched_summaries: list[str] = []
        for did in matched_doc_ids[:12]:
            d_obj = doc_map.get(did, {})
            dsum = (d_obj.get("doc_summary") or "").strip()
            if dsum:
                matched_summaries.append(f"- 《{d_obj.get('filename', '')}》摘要：{dsum[:200]}")

        for rank, item in enumerate(picked, 1):
            pnum = item["page_index"] + 1
            sim_pct = int(round(item["similarity"] * 100))
            zh_txt = item["zh"]
            orig_txt = item["orig"]
            if include_bilingual and zh_txt and orig_txt and zh_txt != orig_txt:
                body = f"中文译文：{zh_txt[:420]}\n原语种文本（{item['language_name']}）：{orig_txt[:260]}"
            else:
                body = (zh_txt or orig_txt)[:580]
            terms_str = "、".join(item["matched_terms"][:5]) if item["matched_terms"] else "语境相关"
            context_lines.append(
                f"[依据#{rank} | 相似度 {sim_pct}% | 语种：{item['language_name']} | 命中词：{terms_str}] 《{item['filename']}》 第 {pnum} 页：\n{body}"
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
        for d in docs[:35]:
            lang_lbl = doc_lang_label.get(d["id"], "")
            meta_tag = " / ".join(x for x in [lang_lbl, d.get("country", "")] if x)
            doc_catalog_lines.append(f"《{d['filename']}》({meta_tag or '未知'}, {d.get('page_count', 0)}页)")

        outline_str = "\n".join(
            f"- 维度 {i + 1}：{sq['title']}（聚焦：{sq.get('focus') or '全面梳理'}）"
            for i, sq in enumerate(sub_queries)
        )

        detail_instruction = {
            "comprehensive": (
                "请按照规范 Markdown 格式输出**结构完整、逻辑严密、内容详实的长篇研究报告**：\n"
                "1. 先用 `## 一、总体综述与覆盖文献清单` 总结全库检索成果，并**必须生成一个标准的 Markdown 对比表格**（`| 文献名称 | 语种 | 关键页码 | 核心涉及维度与结论 |`），汇总主要命中篇目；\n"
                "2. 随后围绕智能体规划的各个维度，分设 `## 二、...`、`### ...` 章节展开深入论述，**逐一覆盖命中的多篇文献**，严格区分“直接/显性记述”与“间接/背景性提及”；\n"
                "3. 关键原文片段请使用 `> 引用` 块给出中/外文互证，重点概念用 `**加粗**`，每处结论标注来源 `[#编号 · 《文件名》 第 N 页]`；\n"
                "4. 最后给出 `## 结语与跨文献综合研判`（含检索覆盖与语种盲区说明），**务必完整收尾，禁止中途截断或使用“……略”**。"
            ),
            "academic": (
                "请采用**学术研究综述 Markdown 格式**完整作答：\n"
                "1. 先列出总论与**Markdown 文献对比总表**；\n"
                "2. 从文献学与跨文化视角逐维比对不同语种（如英文、德文、俄文、越南文、中文）记述差异与术语演变；\n"
                "3. 结合 `>` 引文块和 `[#编号 · 《文件名》 第 N 页]` 完整收尾。"
            ),
            "standard": (
                "请使用清晰的 Markdown 标题、加粗重点与汇总表格，完整覆盖检索到的核心文献并标注 `[#编号 · 《文件名》 第 N 页]`。"
            ),
        }.get(detail_level, "请用规范 Markdown 格式全面作答并标注出处。")

        # Retrieve relevant figures & original page images from matched literature
        retrieved_images = (
            self._collect_rag_images(blocks, picked, doc_map, enriched_query, weighted_terms, max_images=8)
            if include_images
            else []
        )
        image_hint_lines = [
            f"- [图#{im['rank']} | {'插图裁剪' if im['kind'] == 'figure' else '文献原页'} | 《{im['filename']}》 第 {im['page_number']} 页] URL: {im['url']} | 说明: {im['caption'][:120]}"
            for im in retrieved_images
        ]
        image_prompt_block = (
            "\n可引用渲染的馆藏文献图片/插图资源（若正文中合适插图互证，请直接使用 Markdown 图片语法 `![图注说明](URL)` 嵌入对应位置）：\n"
            + "\n".join(image_hint_lines)
            + "\n"
            if image_hint_lines
            else ""
        )

        summary_block = ("\n相关命中文档摘要参考：\n" + "\n".join(matched_summaries) + "\n") if matched_summaries else ""
        graph_rag_block = (
            "\n【GraphRAG 领域本体与知识图谱多跳三元组依据】\n"
            + "\n".join(graph_rag_res.get("triple_lines") or [])
            + "\n"
            if graph_rag_res.get("triple_lines")
            else ""
        )
        att_prompt_block = ("\n【用户随问上传的图片/文档内容】\n" + "\n\n".join(att_blocks) + "\n") if att_blocks else ""
        expanded_preview = {k: v for k, v in cross_map.items() if v}

        step4_running = {
            "step": "synthesize",
            "title": "长篇 Markdown 综合撰写",
            "status": "running",
            "thought": (
                f"规划、多轮检索与图片召回已全部完成（耗时 {retrieval_ms} ms，命中图片 {len(retrieved_images)} 张），"
                "正在先流式输出完整图文回答正文，生成结束后自动呈现检索依据与知识图谱..."
            ),
            "badges": [f"输出上限 {max_tokens} tokens", f"关联图片 {len(retrieved_images)} 张"],
        }
        agent_steps.append(step4_running)
        yield f"data: {json.dumps({'type': 'agent_step', 'step': step4_running}, ensure_ascii=False)}\n\n"

        # Detect geographical mentions across retrieved snippets to decide real-map rendering
        evidence_text_blob = "\n".join(str(c.get("zh_excerpt") or c.get("excerpt") or "") for c in citations[:16])
        geo_mentions_in_hits = geo_service.scan_text_mentions(evidence_text_blob, max_hits=6)
        if map_mode == "off":
            should_render_map = False
        elif map_mode == "always":
            should_render_map = True
        else:
            should_render_map = planned_map or len(geo_mentions_in_hits) >= 2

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
            "agent_intent": plan.get("intent", ""),
            "agent_steps": agent_steps,
            "images": retrieved_images,
            "memory_used_turns": len(recent_history) // 2,
            "needs_kg": should_render_kg,
            "kg_reason": kg_reason,
            "use_graph_rag": use_graph_rag,
            "graph_rag_triples": len(graph_rag_res.get("edges") or []),
            "needs_map": should_render_map,
            "map_reason": map_reason,
            "settings": {
                "top_k": top_k,
                "max_per_doc": max_per_doc,
                "min_similarity": min_sim,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "detail_level": detail_level,
                "cross_lingual_expand": cross_lingual_expand,
                "show_evidence_process": show_process,
                "agent_multi_round": agent_multi_round,
                "enable_memory": enable_memory,
                "include_images": include_images,
                "use_graph_rag": use_graph_rag,
                "kg_mode": kg_mode,
                "map_mode": map_mode,
            },
        }

        catalog_str = "；".join(doc_catalog_lines)
        if len(docs) > len(doc_catalog_lines):
            catalog_str += f"……（共计 {len(docs)} 篇）"

        prompt = (
            f"【智能体检索概览】共扫描 {len(docs)} 篇馆藏文献、{len(entries)} 个有效文本块，经两轮跨语种召回锁定 {len(picked)} 条高相关依据（覆盖 {len(matched_doc_ids)} 篇文献）及 {len(retrieved_images)} 张关联文献图片。\n"
            f"【智能体研究大纲】目标：{plan.get('intent', '')}\n{outline_str}\n"
            f"【馆藏文献样例】{catalog_str}\n"
            f"{summary_block}"
            f"{graph_rag_block}"
            f"{att_prompt_block}"
            f"{image_prompt_block}\n"
            f"【输出规范与要求】\n{detail_instruction}\n\n"
            "以下是按相关度排序的双语检索依据片段（含编号、相似度、语种、文件名、页码与双语文本）：\n\n"
            + "\n\n".join(context_lines)
            + f"\n\n用户问题：{q}"
        )

        messages: list[dict[str, str]] = [
            {
                "role": "system",
                "content": (
                    "你是“文澜智析”跨语种多文档研究智能体。请严格基于双语检索依据、关联图片资源、用户附件及对话记忆撰写规范的 Markdown 研究报告，"
                    "善用标题层级、加粗重点、Markdown 对比表格、内嵌文献图片 `![图注](url)` 与引文标注，做到全面详尽、逻辑自洽、完整收尾，绝不虚构原文不存在的内容。"
                ),
            }
        ]
        # Inject prior conversation memory turns (compressed concisely) like ChatGPT
        for hm in recent_history:
            h_role = "assistant" if hm.get("role") == "assistant" else "user"
            h_txt = str(hm.get("content") or "").strip()
            if h_txt:
                messages.append({"role": h_role, "content": h_txt[:1200]})
        messages.append({"role": "user", "content": prompt})

        runtime_info = self.resolve_runtime_llm("general")
        char_limit = 16000 if runtime_info["is_local"] else 38000
        kg_cb = (
            (
                lambda full_ans: self._extract_rag_knowledge_graph(
                    q,
                    full_ans,
                    citations,
                    kg_reason=kg_reason,
                    base_subgraph=graph_rag_res.get("subgraph"),
                    ontology=active_ontology,
                )
            )
            if (should_render_kg or graph_rag_res.get("hit")) and kg_mode != "off"
            else None
        )
        geo_cb = (
            (
                lambda full_ans: self._extract_rag_geo_map(
                    q,
                    full_ans,
                    citations,
                    doc_map,
                    map_reason=map_reason,
                    docs_inventory=[
                        (
                            f"《{d['filename']}》({doc_lang_label.get(d['id'], '')}, "
                            f"{d.get('country', '') or '未知国别'}, "
                            f"{(self._parse_year_int(None, d['filename']) or '年代待考')})"
                        )
                        for d in docs[:45]
                    ],
                )
            )
            if should_render_map
            else None
        )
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
                session_id=sid,
                owner_id=owner_id,
            ),
            max_tokens=max_tokens,
            temperature=temperature,
            char_limit_override=char_limit,
            rag_trace=rag_trace,
            emit_citations_after=True,
            synth_step_base=step4_running,
            kg_extractor=kg_cb,
            geo_extractor=geo_cb,
        )


ai_service = PaddleAIService()
