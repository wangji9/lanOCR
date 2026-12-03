from __future__ import annotations

import concurrent.futures
import json
import logging
import re
import threading
import uuid
from typing import Any, Iterator

import httpx

from app.core.config import settings
from app.core.database import db

logger = logging.getLogger("lanocr.ai")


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
        self._translate_pool = concurrent.futures.ThreadPoolExecutor(
            max_workers=max(2, settings.translate_workers),
            thread_name_prefix="lanocr-trans",
        )
        # Dedicated executor for parallel page/section summaries alongside OCR & translation
        self._summary_pool = concurrent.futures.ThreadPoolExecutor(
            max_workers=3,
            thread_name_prefix="lanocr-sum",
        )
        # Dedicated coordinator pool for per-page translation tasks
        self._page_trans_pool = concurrent.futures.ThreadPoolExecutor(
            max_workers=3,
            thread_name_prefix="lanocr-pagetrans",
        )

    def check_llm_health(self) -> tuple[bool, str]:
        base = settings.llm_base_url.rstrip("/")
        # Ollama supports /v1/models or root /api/tags
        try:
            with httpx.Client(timeout=3.0) as client:
                r = client.get(f"{base}/models")
                if r.status_code == 200:
                    return True, settings.llm_model
        except Exception:
            pass
        return False, settings.llm_model

    def _get_pp_translator(self) -> Any:
        """Lazy-init PaddleOCR's official PPDocTranslation pipeline."""
        if self._pp_translator is not None:
            return self._pp_translator
        with self._trans_lock:
            if self._pp_translator is not None:
                return self._pp_translator
            try:
                from paddleocr import PPDocTranslation

                chat_bot_config = {
                    "module_name": "chat_bot",
                    "model_name": settings.llm_model,
                    "base_url": settings.llm_base_url,
                    "api_type": "openai",
                    "api_key": settings.llm_api_key,
                }
                self._pp_translator = PPDocTranslation(
                    use_doc_orientation_classify=False,
                    use_doc_unwarping=False,
                    use_seal_recognition=False,
                    use_table_recognition=False,
                    use_formula_recognition=False,
                    use_chart_recognition=False,
                    chat_bot_config=chat_bot_config,
                )
                logger.info("PaddleOCR PPDocTranslation initialized with %s", settings.llm_model)
            except Exception as exc:
                logger.warning("PPDocTranslation init failed, using direct prompt fallback: %s", exc)
                self._pp_translator = None
            return self._pp_translator

    def _chat_completion(
        self, messages: list[dict[str, str]], temperature: float = 0.15, max_tokens: int = 2048
    ) -> str:
        url = settings.llm_base_url.rstrip("/") + "/chat/completions"
        headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
        payload = {
            "model": settings.llm_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        with httpx.Client(timeout=120.0) as client:
            resp = client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            raw = resp.json()["choices"][0]["message"]["content"]
            return _strip_think_tags(raw)

    def translate_text_to_zh(self, text: str, source_lang_name: str = "") -> str:
        clean = (text or "").strip()
        if not clean:
            return ""
        # Use PaddleOCR's PPDocTranslation when available for markdown/table/formula fidelity
        translator = self._get_pp_translator()
        if translator is not None and len(clean) >= 24:
            try:
                res = translator.translate(
                    [{"markdown_texts": clean, "page_index": 0}],
                    target_language="zh",
                    chunk_size=3500,
                )
                if res:
                    first = res[0]
                    md = getattr(first, "markdown", None)
                    if isinstance(md, dict) and md.get("markdown_texts"):
                        return _strip_think_tags(str(md["markdown_texts"]))
                    if isinstance(first, dict):
                        txt = first.get("markdown_texts") or (first.get("markdown") or {}).get("markdown_texts")
                        if txt:
                            return _strip_think_tags(str(txt))
            except Exception as exc:
                logger.debug("PPDocTranslation single-block fallback to chat API: %s", exc)

        lang_hint = f"（源语言：{source_lang_name}）" if source_lang_name else ""
        prompt = (
            f"请将以下文档内容精准翻译为简体中文{lang_hint}。"
            "保留专有名词、数字、公式及 HTML/Markdown 表格结构，只输出译文，不要附加解释：\n\n"
            f"{clean}"
        )
        return self._chat_completion(
            [
                {"role": "system", "content": "你是精通多语种与小语种的专业文档翻译专家，译文准确流畅。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            max_tokens=2048,
        )

    def translate_blocks_subset(
        self, page_id: str, blocks: list[dict[str, Any]], force: bool = False
    ) -> list[tuple[str, str]]:
        """Translate a single page's blocks concurrently and persist immediately."""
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
            futures = {
                self._translate_pool.submit(self.translate_text_to_zh, item["src"], item["lang"]): item["id"]
                for item in pending
            }
            for fut in concurrent.futures.as_completed(futures):
                bid = futures[fut]
                try:
                    zh = fut.result()
                except Exception as exc:
                    logger.warning("Block %s translation failed: %s", bid, exc)
                    zh = ""
                if zh:
                    updates.append((bid, zh))

        if updates:
            db.update_block_translations(updates)
            zh_map = dict(updates)
            md_parts = [
                (zh_map.get(b["id"]) or b.get("translated_content") or b.get("edited_content") or b.get("content") or "").strip()
                for b in blocks
            ]
            db.update_page_translated_markdown(page_id, "\n\n".join(x for x in md_parts if x))

        return updates

    def translate_document(self, doc_id: str, force: bool = False) -> dict[str, Any]:
        doc = db.get_document(doc_id)
        if not doc:
            raise ValueError("文档不存在")

        pages = db.get_document_pages_with_blocks(doc_id)
        if not pages:
            return doc

        db.update_document(doc_id, translation_status="translating")
        try:
            blocks_to_translate: list[dict[str, Any]] = []
            for p in pages:
                for b in p.get("blocks", []):
                    src = (b.get("edited_content") or b.get("content") or "").strip()
                    if not src:
                        continue
                    if not force and (b.get("translated_content") or "").strip():
                        continue
                    # Skip pure Chinese blocks unless forced
                    if not force and b.get("language_code") == "zh":
                        blocks_to_translate.append({"id": b["id"], "zh": src, "skip": True})
                    else:
                        blocks_to_translate.append(
                            {
                                "id": b["id"],
                                "src": src,
                                "lang": b.get("language_name", ""),
                                "skip": False,
                            }
                        )

            updates: list[tuple[str, str]] = []
            pending = [item for item in blocks_to_translate if not item["skip"]]
            for item in blocks_to_translate:
                if item["skip"]:
                    updates.append((item["id"], item["zh"]))

            if pending:
                futures = {
                    self._translate_pool.submit(self.translate_text_to_zh, item["src"], item["lang"]): item["id"]
                    for item in pending
                }
                for fut in concurrent.futures.as_completed(futures):
                    bid = futures[fut]
                    try:
                        zh = fut.result()
                    except Exception as exc:
                        logger.warning("Block %s translation failed: %s", bid, exc)
                        zh = ""
                    if zh:
                        updates.append((bid, zh))

            if updates:
                db.update_block_translations(updates)

            # Rebuild per-page translated markdown
            refreshed_pages = db.get_document_pages_with_blocks(doc_id)
            for p in refreshed_pages:
                parts = [
                    (b.get("translated_content") or b.get("edited_content") or b.get("content") or "").strip()
                    for b in p.get("blocks", [])
                ]
                db.update_page_translated_markdown(p["id"], "\n\n".join(x for x in parts if x))

            updated_doc = db.update_document(doc_id, translation_status="completed")
            assert updated_doc is not None
            return updated_doc
        except Exception as exc:
            logger.exception("Document translation failed for %s: %s", doc_id, exc)
            db.update_document(doc_id, translation_status="failed")
            raise

    # --- AI Multi-Level Summarization ---
    def summarize_single_page(
        self, doc_id: str, page_index: int, blocks: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Summarize a single page from its blocks and upsert immediately into SQLite."""
        txt = self._page_text_for_ai({"page_index": page_index, "blocks": blocks})[:3500]
        if not txt:
            content = "本页无有效文本内容。"
        else:
            content = self._chat_completion(
                [
                    {"role": "system", "content": "请用简体中文精炼总结当前页核心内容（80-160字），分点简述。"},
                    {"role": "user", "content": f"第 {page_index + 1} 页内容：\n{txt}"},
                ],
                temperature=0.2,
                max_tokens=450,
            )
        title = f"第 {page_index + 1} 页摘要"
        db.upsert_summary(doc_id, "page", str(page_index), title, content)
        return {
            "id": str(uuid.uuid4()),
            "ref_key": str(page_index),
            "title": title,
            "content": content,
        }

    def generate_summaries(self, doc_id: str, scope: str = "document", force: bool = False) -> list[dict[str, Any]]:
        if not force:
            cached = db.list_summaries(doc_id, scope)
            if cached:
                return cached

        doc = db.get_document(doc_id)
        if not doc:
            raise ValueError("文档不存在")
        pages = db.get_document_pages_with_blocks(doc_id)
        if not pages:
            return []

        items: list[dict[str, Any]] = []
        if scope == "document":
            snippets: list[str] = []
            for p in pages[:30]:
                page_txt = self._page_text_for_ai(p)[:900]
                if page_txt:
                    snippets.append(f"【第 {p['page_index'] + 1} 页】\n{page_txt}")
            joined = "\n\n".join(snippets)[:11000]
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
                max_tokens=1500,
            )
            items.append(
                {
                    "id": str(uuid.uuid4()),
                    "ref_key": "document",
                    "title": f"全文总结 · {doc['filename']}",
                    "content": summary_text,
                }
            )
        elif scope == "page":
            def _sum_page(p: dict[str, Any]) -> dict[str, Any]:
                txt = self._page_text_for_ai(p)[:3500]
                if not txt:
                    content = "本页无有效文本内容。"
                else:
                    content = self._chat_completion(
                        [
                            {"role": "system", "content": "请用简体中文精炼总结当前页核心内容（80-160字），分点简述。"},
                            {"role": "user", "content": f"第 {p['page_index'] + 1} 页内容：\n{txt}"},
                        ],
                        temperature=0.2,
                        max_tokens=450,
                    )
                return {
                    "id": str(uuid.uuid4()),
                    "ref_key": str(p["page_index"]),
                    "title": f"第 {p['page_index'] + 1} 页摘要",
                    "content": content,
                }

            futures = [self._summary_pool.submit(_sum_page, p) for p in pages]
            for fut in futures:
                items.append(fut.result())
        elif scope == "section":
            sections = self._group_pages_into_sections(pages)
            def _sum_sec(sec: dict[str, Any]) -> dict[str, Any]:
                content = self._chat_completion(
                    [
                        {"role": "system", "content": "请用简体中文总结该章节的核心情节或要点（120-250字）。"},
                        {"role": "user", "content": f"章节《{sec['title']}》内容：\n{sec['text'][:4500]}"},
                    ],
                    temperature=0.2,
                    max_tokens=600,
                )
                return {
                    "id": str(uuid.uuid4()),
                    "ref_key": sec["ref_key"],
                    "title": f"{sec['title']}（第 {sec['start_page'] + 1} 页起）",
                    "content": content,
                }

            futures = [self._summary_pool.submit(_sum_sec, s) for s in sections]
            for fut in futures:
                items.append(fut.result())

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

    def stream_chat_with_document(self, doc_id: str, question: str) -> Iterator[str]:
        """Yield SSE chunks (`citations`, `delta`, `done`, `error`) while streaming LLM tokens."""
        try:
            _, _, citations, messages = self._prepare_chat_context(doc_id, question)
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': str(exc)}, ensure_ascii=False)}\n\n"
            return

        yield f"data: {json.dumps({'type': 'citations', 'citations': citations}, ensure_ascii=False)}\n\n"

        url = settings.llm_base_url.rstrip("/") + "/chat/completions"
        headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
        payload = {
            "model": settings.llm_model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": 1500,
            "stream": True,
        }

        chunks: list[str] = []
        in_think = False
        pending_buf = ""

        try:
            with httpx.Client(timeout=120.0) as client:
                with client.stream("POST", url, json=payload, headers=headers) as resp:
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

                        # Filter any <think>...</think> reasoning block smoothly while streaming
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
        except Exception as exc:
            logger.exception("Streaming chat failed for %s: %s", doc_id, exc)
            if not chunks:
                yield f"data: {json.dumps({'type': 'error', 'message': f'对话服务调用失败：{exc}'}, ensure_ascii=False)}\n\n"
                return

        full_answer = _strip_think_tags("".join(chunks)).strip() or "未能生成有效回复，请重试。"
        saved_msg = db.add_chat_message(str(uuid.uuid4()), doc_id, "assistant", full_answer, citations)
        yield f"data: {json.dumps({'type': 'done', 'message': saved_msg}, ensure_ascii=False)}\n\n"


ai_service = PaddleAIService()
