from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.core.config import settings


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    """Thread-safe SQLite persistence for batches, documents, pages, blocks, summaries, and Q&A."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or settings.db_path
        self._lock = threading.RLock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = sqlite3.connect(str(self.db_path), timeout=30, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS batches (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    preprocess_mode TEXT NOT NULL DEFAULT 'auto',
                    status TEXT NOT NULL DEFAULT 'queued',
                    total_docs INTEGER NOT NULL DEFAULT 0,
                    completed_docs INTEGER NOT NULL DEFAULT 0,
                    failed_docs INTEGER NOT NULL DEFAULT 0,
                    progress REAL NOT NULL DEFAULT 0.0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    batch_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    file_ext TEXT NOT NULL,
                    file_size INTEGER NOT NULL,
                    source_path TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT '默认文档集',
                    country TEXT NOT NULL DEFAULT '',
                    preprocess_mode TEXT NOT NULL DEFAULT 'auto',
                    detected_quality TEXT NOT NULL DEFAULT 'unknown',
                    status TEXT NOT NULL DEFAULT 'queued',
                    stage TEXT NOT NULL DEFAULT '等待处理',
                    progress REAL NOT NULL DEFAULT 0.0,
                    page_count INTEGER NOT NULL DEFAULT 0,
                    processed_pages INTEGER NOT NULL DEFAULT 0,
                    primary_language TEXT DEFAULT '',
                    languages_json TEXT NOT NULL DEFAULT '[]',
                    translation_status TEXT NOT NULL DEFAULT 'none',
                    metrics_json TEXT NOT NULL DEFAULT '{}',
                    error_message TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (batch_id) REFERENCES batches(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS pages (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    page_index INTEGER NOT NULL,
                    width INTEGER NOT NULL,
                    height INTEGER NOT NULL,
                    original_image_path TEXT NOT NULL,
                    preprocessed_image_path TEXT NOT NULL,
                    detected_quality TEXT NOT NULL DEFAULT 'unknown',
                    preprocess_ops_json TEXT NOT NULL DEFAULT '[]',
                    primary_language TEXT DEFAULT '',
                    languages_json TEXT NOT NULL DEFAULT '[]',
                    markdown_content TEXT NOT NULL DEFAULT '',
                    translated_markdown TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS blocks (
                    id TEXT PRIMARY KEY,
                    page_id TEXT NOT NULL,
                    document_id TEXT NOT NULL,
                    page_index INTEGER NOT NULL,
                    block_order INTEGER NOT NULL,
                    block_label TEXT NOT NULL,
                    bbox_json TEXT NOT NULL,
                    polygon_json TEXT NOT NULL DEFAULT '[]',
                    content TEXT NOT NULL,
                    edited_content TEXT,
                    translated_content TEXT DEFAULT '',
                    image_path TEXT DEFAULT '',
                    language_code TEXT DEFAULT '',
                    language_name TEXT DEFAULT '',
                    language_native TEXT DEFAULT '',
                    confidence REAL DEFAULT 1.0,
                    FOREIGN KEY (page_id) REFERENCES pages(id) ON DELETE CASCADE,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS summaries (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    ref_key TEXT NOT NULL,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS chat_messages (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    citations_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_docs_batch ON documents(batch_id);
                CREATE INDEX IF NOT EXISTS idx_pages_doc ON pages(document_id, page_index);
                CREATE INDEX IF NOT EXISTS idx_blocks_page ON blocks(page_id, block_order);
                CREATE INDEX IF NOT EXISTS idx_blocks_doc ON blocks(document_id, page_index, block_order);
                CREATE INDEX IF NOT EXISTS idx_summaries_doc ON summaries(document_id, scope);
                CREATE INDEX IF NOT EXISTS idx_chat_doc ON chat_messages(document_id, created_at);
                """
            )
            # Safe migrations for existing databases
            self._ensure_column(conn, "documents", "country", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "documents", "translation_status", "TEXT NOT NULL DEFAULT 'none'")
            self._ensure_column(conn, "pages", "translated_markdown", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "blocks", "translated_content", "TEXT DEFAULT ''")
            self._ensure_column(conn, "blocks", "image_path", "TEXT DEFAULT ''")

    @staticmethod
    def _ensure_column(conn: sqlite3.Connection, table: str, col: str, col_def: str) -> None:
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if col not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")

    # --- Batch helpers ---
    def create_batch(self, batch_id: str, name: str, preprocess_mode: str, total_docs: int) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO batches (id, name, preprocess_mode, status, total_docs, created_at, updated_at)
                VALUES (?, ?, ?, 'queued', ?, ?, ?)
                """,
                (batch_id, name, preprocess_mode, total_docs, now, now),
            )
        return self.get_batch(batch_id)  # type: ignore[return-value]

    def get_batch(self, batch_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
            return dict(row) if row else None

    def list_batches(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM batches ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def recompute_batch(self, batch_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            docs = conn.execute(
                "SELECT status, progress FROM documents WHERE batch_id = ?", (batch_id,)
            ).fetchall()
            if not docs:
                return self.get_batch(batch_id)
            total = len(docs)
            completed = sum(1 for d in docs if d["status"] == "completed")
            failed = sum(1 for d in docs if d["status"] == "failed")
            avg_progress = sum(float(d["progress"]) for d in docs) / total
            if completed + failed == total:
                status = "completed" if failed == 0 else ("failed" if completed == 0 else "partial")
            elif any(d["status"] == "processing" for d in docs):
                status = "processing"
            else:
                status = "queued"
            conn.execute(
                """
                UPDATE batches
                SET total_docs = ?, completed_docs = ?, failed_docs = ?,
                    progress = ?, status = ?, updated_at = ?
                WHERE id = ?
                """,
                (total, completed, failed, round(avg_progress, 2), status, utc_now(), batch_id),
            )
        return self.get_batch(batch_id)

    # --- Document helpers ---
    def create_document(
        self,
        doc_id: str,
        batch_id: str,
        filename: str,
        file_ext: str,
        file_size: int,
        source_path: str,
        category: str,
        preprocess_mode: str,
        country: str = "",
    ) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    id, batch_id, filename, file_ext, file_size, source_path,
                    category, country, preprocess_mode, status, stage, progress, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', '排队中', 0.0, ?, ?)
                """,
                (
                    doc_id,
                    batch_id,
                    filename,
                    file_ext,
                    file_size,
                    source_path,
                    category,
                    country,
                    preprocess_mode,
                    now,
                    now,
                ),
            )
        return self.get_document(doc_id)  # type: ignore[return-value]

    def update_document(self, doc_id: str, **fields: Any) -> dict[str, Any] | None:
        if not fields:
            return self.get_document(doc_id)
        if "languages" in fields:
            fields["languages_json"] = json.dumps(fields.pop("languages"), ensure_ascii=False)
        if "metrics" in fields:
            fields["metrics_json"] = json.dumps(fields.pop("metrics"), ensure_ascii=False)
        fields["updated_at"] = utc_now()
        cols = ", ".join(f"{k} = ?" for k in fields)
        vals = list(fields.values()) + [doc_id]
        with self.connect() as conn:
            conn.execute(f"UPDATE documents SET {cols} WHERE id = ?", vals)
        doc = self.get_document(doc_id)
        if doc:
            self.recompute_batch(doc["batch_id"])
        return doc

    def _hydrate_doc(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["languages"] = json.loads(d.pop("languages_json") or "[]")
        d["metrics"] = json.loads(d.pop("metrics_json") or "{}")
        d.setdefault("country", "")
        d.setdefault("translation_status", "none")
        return d

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
            return self._hydrate_doc(row) if row else None

    def list_documents(
        self,
        batch_id: str | None = None,
        status: str | None = None,
        language: str | None = None,
        country: str | None = None,
        category: str | None = None,
        query: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if batch_id:
            clauses.append("batch_id = ?")
            params.append(batch_id)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if country:
            clauses.append("country = ?")
            params.append(country)
        if category:
            clauses.append("category = ?")
            params.append(category)
        if query:
            clauses.append("filename LIKE ?")
            params.append(f"%{query}%")
        if date_from:
            clauses.append("substr(created_at, 1, 10) >= ?")
            params.append(date_from[:10])
        if date_to:
            clauses.append("substr(created_at, 1, 10) <= ?")
            params.append(date_to[:10])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM documents {where} ORDER BY created_at DESC", params
            ).fetchall()
            docs = [self._hydrate_doc(r) for r in rows]
        if language:
            docs = [
                d
                for d in docs
                if d.get("primary_language") == language
                or any(l.get("code") == language for l in d.get("languages", []))
            ]
        return docs

    def delete_document(self, doc_id: str) -> dict[str, Any] | None:
        doc = self.get_document(doc_id)
        if not doc:
            return None
        with self.connect() as conn:
            conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        self.recompute_batch(doc["batch_id"])
        return doc

    # --- Page & Block helpers ---
    def clear_document_results(self, doc_id: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM blocks WHERE document_id = ?", (doc_id,))
            conn.execute("DELETE FROM pages WHERE document_id = ?", (doc_id,))
            conn.execute("DELETE FROM summaries WHERE document_id = ?", (doc_id,))

    def upsert_page(
        self,
        page_id: str,
        document_id: str,
        page_index: int,
        width: int,
        height: int,
        original_image_path: str,
        preprocessed_image_path: str,
        detected_quality: str,
        preprocess_ops: list[str],
        primary_language: str,
        languages: list[dict[str, Any]],
        markdown_content: str,
        translated_markdown: str = "",
        status: str = "completed",
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO pages (
                    id, document_id, page_index, width, height,
                    original_image_path, preprocessed_image_path,
                    detected_quality, preprocess_ops_json,
                    primary_language, languages_json, markdown_content, translated_markdown,
                    status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    page_id,
                    document_id,
                    page_index,
                    width,
                    height,
                    original_image_path,
                    preprocessed_image_path,
                    detected_quality,
                    json.dumps(preprocess_ops, ensure_ascii=False),
                    primary_language,
                    json.dumps(languages, ensure_ascii=False),
                    markdown_content,
                    translated_markdown,
                    status,
                    utc_now(),
                ),
            )

    def insert_blocks(self, blocks: list[dict[str, Any]]) -> None:
        if not blocks:
            return
        with self.connect() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO blocks (
                    id, page_id, document_id, page_index, block_order, block_label,
                    bbox_json, polygon_json, content, edited_content, translated_content,
                    image_path, language_code, language_name, language_native, confidence
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        b["id"],
                        b["page_id"],
                        b["document_id"],
                        b["page_index"],
                        b["block_order"],
                        b["block_label"],
                        json.dumps(b["bbox"], ensure_ascii=False),
                        json.dumps(b.get("polygon", []), ensure_ascii=False),
                        b["content"],
                        b.get("edited_content"),
                        b.get("translated_content", ""),
                        b.get("image_path", ""),
                        b.get("language_code", ""),
                        b.get("language_name", ""),
                        b.get("language_native", ""),
                        float(b.get("confidence", 1.0)),
                    )
                    for b in blocks
                ],
            )

    def update_block_translations(self, updates: list[tuple[str, str]]) -> None:
        if not updates:
            return
        with self.connect() as conn:
            conn.executemany(
                "UPDATE blocks SET translated_content = ? WHERE id = ?",
                [(zh, bid) for bid, zh in updates],
            )

    def update_page_translated_markdown(self, page_id: str, translated_markdown: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE pages SET translated_markdown = ? WHERE id = ?",
                (translated_markdown, page_id),
            )

    def get_document_pages_with_blocks(self, doc_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            page_rows = conn.execute(
                "SELECT * FROM pages WHERE document_id = ? ORDER BY page_index ASC", (doc_id,)
            ).fetchall()
            block_rows = conn.execute(
                """
                SELECT * FROM blocks
                WHERE document_id = ?
                ORDER BY page_index ASC, block_order ASC
                """,
                (doc_id,),
            ).fetchall()

        blocks_by_page: dict[str, list[dict[str, Any]]] = {}
        for br in block_rows:
            b = dict(br)
            b["bbox"] = json.loads(b.pop("bbox_json") or "[0,0,0,0]")
            b["polygon"] = json.loads(b.pop("polygon_json") or "[]")
            b.setdefault("translated_content", "")
            b.setdefault("image_path", "")
            blocks_by_page.setdefault(b["page_id"], []).append(b)

        pages: list[dict[str, Any]] = []
        for pr in page_rows:
            p = dict(pr)
            p["preprocess_ops"] = json.loads(p.pop("preprocess_ops_json") or "[]")
            p["languages"] = json.loads(p.pop("languages_json") or "[]")
            p.setdefault("translated_markdown", "")
            p["blocks"] = blocks_by_page.get(p["id"], [])
            pages.append(p)
        return pages

    def update_block_content(
        self, block_id: str, edited_content: str | None = None, translated_content: str | None = None
    ) -> dict[str, Any] | None:
        with self.connect() as conn:
            if edited_content is not None:
                conn.execute("UPDATE blocks SET edited_content = ? WHERE id = ?", (edited_content, block_id))
            if translated_content is not None:
                conn.execute("UPDATE blocks SET translated_content = ? WHERE id = ?", (translated_content, block_id))
            row = conn.execute("SELECT * FROM blocks WHERE id = ?", (block_id,)).fetchone()
            if not row:
                return None
            b = dict(row)
            b["bbox"] = json.loads(b.pop("bbox_json") or "[0,0,0,0]")
            b["polygon"] = json.loads(b.pop("polygon_json") or "[]")
            return b

    def get_block(self, doc_id: str, block_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM blocks WHERE document_id = ? AND id = ?", (doc_id, block_id)
            ).fetchone()
            if not row:
                return None
            b = dict(row)
            b["bbox"] = json.loads(b.pop("bbox_json") or "[0,0,0,0]")
            b["polygon"] = json.loads(b.pop("polygon_json") or "[]")
            return b

    def get_page(self, doc_id: str, page_index: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM pages WHERE document_id = ? AND page_index = ?",
                (doc_id, page_index),
            ).fetchone()
            if not row:
                return None
            p = dict(row)
            p["preprocess_ops"] = json.loads(p.pop("preprocess_ops_json") or "[]")
            p["languages"] = json.loads(p.pop("languages_json") or "[]")
            p.setdefault("translated_markdown", "")
            return p

    # --- Full-text search across library & single document ---
    def search_library(
        self,
        query: str,
        language: str | None = None,
        country: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        limit: int = 80,
    ) -> list[dict[str, Any]]:
        docs = self.list_documents(
            language=language,
            country=country,
            date_from=date_from,
            date_to=date_to,
        )
        doc_map = {d["id"]: d for d in docs}
        q = query.strip()
        if not q:
            return []
        like = f"%{q}%"
        results: list[dict[str, Any]] = []
        seen_docs: set[str] = set()
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, document_id, page_index, block_order, block_label,
                       content, edited_content, translated_content
                FROM blocks
                WHERE content LIKE ? OR edited_content LIKE ? OR translated_content LIKE ?
                ORDER BY document_id, page_index, block_order
                LIMIT ?
                """,
                (like, like, like, limit * 3),
            ).fetchall()

        for r in rows:
            d = doc_map.get(r["document_id"])
            if not d:
                continue
            text = (r["edited_content"] or r["content"] or "").strip()
            trans = (r["translated_content"] or "").strip()
            snippet = trans if (q.lower() in trans.lower() and q.lower() not in text.lower()) else text
            results.append(
                {
                    "document_id": d["id"],
                    "filename": d["filename"],
                    "primary_language": d["primary_language"],
                    "country": d["country"],
                    "created_at": d["created_at"],
                    "page_index": r["page_index"],
                    "block_id": r["id"],
                    "block_label": r["block_label"],
                    "snippet": snippet[:220],
                    "translated_snippet": trans[:220],
                }
            )
            seen_docs.add(d["id"])
            if len(results) >= limit:
                break

        # Also include filename matches even if blocks didn't match
        for d in docs:
            if q.lower() in d["filename"].lower() and d["id"] not in seen_docs:
                results.append(
                    {
                        "document_id": d["id"],
                        "filename": d["filename"],
                        "primary_language": d["primary_language"],
                        "country": d["country"],
                        "created_at": d["created_at"],
                        "page_index": 0,
                        "block_id": "",
                        "block_label": "doc_title",
                        "snippet": d["filename"],
                        "translated_snippet": "",
                    }
                )
        return results[:limit]

    def search_document(self, doc_id: str, query: str) -> list[dict[str, Any]]:
        q = query.strip()
        if not q:
            return []
        like = f"%{q}%"
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, page_index, block_order, block_label, content, edited_content, translated_content
                FROM blocks
                WHERE document_id = ?
                  AND (content LIKE ? OR edited_content LIKE ? OR translated_content LIKE ?)
                ORDER BY page_index ASC, block_order ASC
                """,
                (doc_id, like, like, like),
            ).fetchall()
        return [
            {
                "block_id": r["id"],
                "page_index": r["page_index"],
                "block_order": r["block_order"],
                "block_label": r["block_label"],
                "snippet": (r["edited_content"] or r["content"] or "")[:200],
                "translated_snippet": (r["translated_content"] or "")[:200],
            }
            for r in rows
        ]

    # --- Summaries ---
    def upsert_summary(self, doc_id: str, scope: str, ref_key: str, title: str, content: str) -> None:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                "DELETE FROM summaries WHERE document_id = ? AND scope = ? AND ref_key = ?",
                (doc_id, scope, ref_key),
            )
            conn.execute(
                """
                INSERT INTO summaries (id, document_id, scope, ref_key, title, content, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (f"{doc_id}:{scope}:{ref_key}", doc_id, scope, ref_key, title, content, now),
            )

    def replace_summaries(self, doc_id: str, scope: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        now = utc_now()
        with self.connect() as conn:
            conn.execute("DELETE FROM summaries WHERE document_id = ? AND scope = ?", (doc_id, scope))
            conn.executemany(
                """
                INSERT INTO summaries (id, document_id, scope, ref_key, title, content, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (it["id"], doc_id, scope, it["ref_key"], it["title"], it["content"], now)
                    for it in items
                ],
            )
        return self.list_summaries(doc_id, scope)

    def list_summaries(self, doc_id: str, scope: str | None = None) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if scope:
                rows = conn.execute(
                    "SELECT * FROM summaries WHERE document_id = ? AND scope = ? ORDER BY rowid ASC",
                    (doc_id, scope),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM summaries WHERE document_id = ? ORDER BY rowid ASC", (doc_id,)
                ).fetchall()
            return [dict(r) for r in rows]

    # --- Chat History ---
    def add_chat_message(
        self, msg_id: str, doc_id: str, role: str, content: str, citations: list[dict[str, Any]]
    ) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO chat_messages (id, document_id, role, content, citations_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (msg_id, doc_id, role, content, json.dumps(citations, ensure_ascii=False), now),
            )
        return {
            "id": msg_id,
            "document_id": doc_id,
            "role": role,
            "content": content,
            "citations": citations,
            "created_at": now,
        }

    def list_chat_messages(self, doc_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM chat_messages WHERE document_id = ? ORDER BY created_at ASC", (doc_id,)
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["citations"] = json.loads(d.pop("citations_json") or "[]")
            out.append(d)
        return out

    def clear_chat_messages(self, doc_id: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM chat_messages WHERE document_id = ?", (doc_id,))


db = Database()
