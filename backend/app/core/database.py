from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.core.config import settings


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_password(password: str, salt: str | None = None) -> str:
    salt_val = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt_val}${base64.urlsafe_b64encode(dk).decode('ascii')}"


def verify_password_hash(password: str, stored: str) -> bool:
    parts = (stored or "").split("$", 2)
    if len(parts) != 3 or parts[0] != "pbkdf2_sha256":
        return False
    _, salt_val, expected = parts
    computed = hash_password(password, salt=salt_val).split("$", 2)[2]
    return hmac.compare_digest(computed, expected)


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
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'user',
                    display_name TEXT NOT NULL DEFAULT '',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    terms_accepted_at TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS rag_attachments (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS batches (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL DEFAULT '',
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
                    owner_id TEXT NOT NULL DEFAULT '',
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
                    translated_pages INTEGER NOT NULL DEFAULT 0,
                    translation_progress REAL NOT NULL DEFAULT 0.0,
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

                CREATE TABLE IF NOT EXISTS ai_profiles (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    provider_type TEXT NOT NULL DEFAULT 'openai',
                    base_url TEXT NOT NULL,
                    api_key TEXT NOT NULL DEFAULT '',
                    model_name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    last_status TEXT NOT NULL DEFAULT 'unknown',
                    last_error TEXT NOT NULL DEFAULT '',
                    last_latency_ms INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS rag_sessions (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL DEFAULT '',
                    title TEXT NOT NULL DEFAULT '新对话',
                    scope_mode TEXT NOT NULL DEFAULT 'all',
                    doc_ids_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS rag_messages (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL DEFAULT '',
                    owner_id TEXT NOT NULL DEFAULT '',
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    scope_mode TEXT NOT NULL DEFAULT 'all',
                    doc_ids_json TEXT NOT NULL DEFAULT '[]',
                    citations_json TEXT NOT NULL DEFAULT '[]',
                    rag_trace_json TEXT NOT NULL DEFAULT '{}',
                    attachments_json TEXT NOT NULL DEFAULT '[]',
                    model_label TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS geo_cache (
                    query_key TEXT PRIMARY KEY,
                    name TEXT NOT NULL DEFAULT '',
                    modern_name TEXT NOT NULL DEFAULT '',
                    lat REAL NOT NULL,
                    lng REAL NOT NULL,
                    country TEXT NOT NULL DEFAULT '',
                    admin_level TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS document_geo_maps (
                    document_id TEXT PRIMARY KEY,
                    map_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS library_geo_atlases (
                    owner_id TEXT PRIMARY KEY,
                    atlas_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS library_ontologies (
                    owner_id TEXT PRIMARY KEY,
                    ontology_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS library_knowledge_graphs (
                    owner_id TEXT PRIMARY KEY,
                    graph_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS liaozhai_map_datasets (
                    owner_id TEXT PRIMARY KEY,
                    source_filename TEXT NOT NULL DEFAULT '',
                    rows_json TEXT NOT NULL DEFAULT '[]',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS document_knowledge_graphs (
                    document_id TEXT PRIMARY KEY,
                    content_hash TEXT NOT NULL DEFAULT '',
                    graph_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
                );
                """
            )
            # Safe migrations for existing databases
            self._ensure_column(conn, "documents", "file_sha256", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "documents", "country", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "documents", "notes", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "documents", "translation_status", "TEXT NOT NULL DEFAULT 'none'")
            self._ensure_column(conn, "documents", "translated_pages", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column(conn, "documents", "translation_progress", "REAL NOT NULL DEFAULT 0.0")
            self._ensure_column(conn, "pages", "translated_markdown", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "blocks", "translated_content", "TEXT DEFAULT ''")
            self._ensure_column(conn, "blocks", "image_path", "TEXT DEFAULT ''")
            self._ensure_column(conn, "rag_messages", "rag_trace_json", "TEXT NOT NULL DEFAULT '{}'")
            self._ensure_column(conn, "rag_messages", "session_id", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "rag_messages", "attachments_json", "TEXT NOT NULL DEFAULT '[]'")
            self._ensure_column(conn, "users", "terms_accepted_at", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "batches", "owner_id", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "documents", "owner_id", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "rag_sessions", "owner_id", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "rag_messages", "owner_id", "TEXT NOT NULL DEFAULT ''")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_rag_msg_session ON rag_messages(session_id, created_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_batches_owner ON batches(owner_id, created_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_docs_owner ON documents(owner_id, created_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_rag_sess_owner ON rag_sessions(owner_id, updated_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_rag_msg_owner ON rag_messages(owner_id, created_at)")

            # Seed default owner (`yinyuanyuan`) and administrator (`admin`) accounts safely
            now = utc_now()
            conn.execute(
                """
                INSERT OR IGNORE INTO users (id, username, password_hash, role, display_name, is_active, created_at, updated_at)
                VALUES ('user-yinyuanyuan', 'yinyuanyuan', ?, 'user', 'yinyuanyuan', 1, ?, ?)
                """,
                (hash_password("xyy@9999"), now, now),
            )
            existing_admin_pw_row = conn.execute(
                "SELECT value FROM app_settings WHERE key = 'auth_password_hash'"
            ).fetchone()
            admin_pw_hash = (
                str(existing_admin_pw_row["value"])
                if (existing_admin_pw_row and str(existing_admin_pw_row["value"]).startswith("pbkdf2_sha256$"))
                else hash_password((settings.access_password or "").strip() or "lanocr@2026")
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO users (id, username, password_hash, role, display_name, is_active, created_at, updated_at)
                VALUES ('user-admin', 'admin', ?, 'admin', '系统管理员', 1, ?, ?)
                """,
                (admin_pw_hash, now, now),
            )

            # Attach legacy flat rag_messages to a default historical session once
            orphan_cnt = conn.execute(
                "SELECT COUNT(*) AS c FROM rag_messages WHERE session_id = ''"
            ).fetchone()["c"]
            if orphan_cnt > 0:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO rag_sessions (id, owner_id, title, scope_mode, doc_ids_json, created_at, updated_at)
                    VALUES ('legacy-default', 'user-yinyuanyuan', '历史对话记录', 'all', '[]', ?, ?)
                    """,
                    (now, now),
                )
                conn.execute("UPDATE rag_messages SET session_id = 'legacy-default' WHERE session_id = ''")

            # Migrate all pre-tenant existing library & chat data to yinyuanyuan's personal library
            for tbl in ("batches", "documents", "rag_sessions", "rag_messages"):
                conn.execute(f"UPDATE {tbl} SET owner_id = 'user-yinyuanyuan' WHERE COALESCE(owner_id, '') = ''")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_docs_sha ON documents(file_sha256)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_docs_name_size ON documents(filename, file_size)")
            # Backfill translated_pages for pre-migration completed translations
            conn.execute(
                """
                UPDATE documents
                SET translated_pages = page_count, translation_progress = 100.0
                WHERE translation_status = 'completed' AND translated_pages = 0 AND page_count > 0
                """
            )

    @staticmethod
    def _ensure_column(conn: sqlite3.Connection, table: str, col: str, col_def: str) -> None:
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if col not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")

    # --- User Account & Ownership helpers ---
    @staticmethod
    def _public_user(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        d.pop("password_hash", None)
        d["is_active"] = bool(d.get("is_active", 1))
        return d

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return dict(row) if row else None

    def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        uname = (username or "").strip().lower()
        if not uname:
            return None
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE LOWER(username) = ?", (uname,)).fetchone()
            return dict(row) if row else None

    def create_user(
        self,
        user_id: str,
        username: str,
        password: str,
        role: str = "user",
        display_name: str = "",
        terms_accepted: bool = False,
    ) -> dict[str, Any]:
        clean_uname = (username or "").strip().lower()
        now = utc_now()
        pw_hash = hash_password(password)
        disp = (display_name or clean_uname).strip()[:40]
        accepted_at = now if terms_accepted else ""
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO users (id, username, password_hash, role, display_name, is_active, terms_accepted_at, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)
                """,
                (user_id, clean_uname, pw_hash, role if role in ("admin", "user") else "user", disp, accepted_at, now, now),
            )
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            assert row is not None
            return self._public_user(row)

    def verify_user_credentials(self, username: str, password: str) -> dict[str, Any] | None:
        u = self.get_user_by_username(username)
        if not u or not bool(u.get("is_active", 1)):
            return None
        if not verify_password_hash(password, str(u.get("password_hash", ""))):
            return None
        return u

    def update_user_password(self, user_id: str, new_password: str) -> bool:
        now = utc_now()
        pw_hash = hash_password(new_password)
        with self.connect() as conn:
            cur = conn.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
                (pw_hash, now, user_id),
            )
        return cur.rowcount > 0

    def list_users(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT u.*, COUNT(d.id) AS doc_count
                FROM users u
                LEFT JOIN documents d ON d.owner_id = u.id
                GROUP BY u.id
                ORDER BY CASE WHEN u.role = 'admin' THEN 0 ELSE 1 END, u.created_at ASC
                """
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            pub = self._public_user(r)
            pub["doc_count"] = int(r["doc_count"] or 0)
            out.append(pub)
        return out

    def set_user_active(self, user_id: str, is_active: bool) -> dict[str, Any] | None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE users SET is_active = ?, updated_at = ? WHERE id = ?",
                (1 if is_active else 0, utc_now(), user_id),
            )
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return self._public_user(row) if row else None

    def register_rag_attachment(self, att_id: str, owner_id: str, filename: str, file_path: str) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO rag_attachments (id, owner_id, filename, file_path, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (att_id, owner_id, filename, file_path, utc_now()),
            )

    def get_rag_attachment(self, att_id: str, owner_id: str | None = None) -> dict[str, Any] | None:
        with self.connect() as conn:
            if owner_id is not None:
                row = conn.execute(
                    "SELECT * FROM rag_attachments WHERE id = ? AND owner_id = ?", (att_id, owner_id)
                ).fetchone()
            else:
                row = conn.execute("SELECT * FROM rag_attachments WHERE id = ?", (att_id,)).fetchone()
            return dict(row) if row else None

    # --- Batch helpers ---
    def create_batch(
        self, batch_id: str, name: str, preprocess_mode: str, total_docs: int, owner_id: str = ""
    ) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO batches (id, owner_id, name, preprocess_mode, status, total_docs, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'queued', ?, ?, ?)
                """,
                (batch_id, owner_id, name, preprocess_mode, total_docs, now, now),
            )
        return self.get_batch(batch_id)  # type: ignore[return-value]

    def get_batch(self, batch_id: str, owner_id: str | None = None) -> dict[str, Any] | None:
        with self.connect() as conn:
            if owner_id is not None:
                row = conn.execute("SELECT * FROM batches WHERE id = ? AND owner_id = ?", (batch_id, owner_id)).fetchone()
            else:
                row = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
            return dict(row) if row else None

    def list_batches(self, limit: int = 50, owner_id: str | None = None) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if owner_id is not None:
                rows = conn.execute(
                    "SELECT * FROM batches WHERE owner_id = ? ORDER BY created_at DESC LIMIT ?", (owner_id, limit)
                ).fetchall()
            else:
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
        notes: str = "",
        file_sha256: str = "",
        owner_id: str = "",
    ) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    id, batch_id, owner_id, filename, file_ext, file_size, file_sha256, source_path,
                    category, country, notes, preprocess_mode, status, stage, progress, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', '排队中', 0.0, ?, ?)
                """,
                (
                    doc_id,
                    batch_id,
                    owner_id,
                    filename,
                    file_ext,
                    file_size,
                    file_sha256,
                    source_path,
                    category,
                    country,
                    notes,
                    preprocess_mode,
                    now,
                    now,
                ),
            )
        return self.get_document(doc_id)  # type: ignore[return-value]

    def find_existing_document(
        self,
        file_sha256: str,
        filename: str,
        file_size: int,
        owner_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Find an existing document matching SHA-256 or (filename, file_size) strictly within owner's library."""
        with self.connect() as conn:
            rows: list[sqlite3.Row] = []
            owner_clause = " AND owner_id = ?" if owner_id is not None else ""
            owner_args: tuple[Any, ...] = (owner_id,) if owner_id is not None else ()
            if file_sha256:
                rows = conn.execute(
                    f"SELECT * FROM documents WHERE file_sha256 = ?{owner_clause} ORDER BY updated_at DESC",
                    (file_sha256, *owner_args),
                ).fetchall()
            if not rows and filename and file_size > 0:
                rows = conn.execute(
                    f"SELECT * FROM documents WHERE filename = ? AND file_size = ?{owner_clause} ORDER BY updated_at DESC",
                    (filename, file_size, *owner_args),
                ).fetchall()
            if not rows:
                return None
            priority = {"completed": 0, "processing": 1, "queued": 2, "paused": 3, "failed": 4}
            best = min(rows, key=lambda r: (priority.get(str(r["status"]), 9), -len(str(r["updated_at"]))))
            fig_ids = self._figure_doc_id_set(conn, doc_id=best["id"])
            return self._hydrate_doc(best, fig_ids)

    def deduplicate_queued_documents(self, owner_id: str | None = None) -> dict[str, int]:
        """Remove redundant unstarted queued/paused duplicates within caller's library."""
        docs = self.list_documents(owner_id=owner_id)
        groups: dict[str, list[dict[str, Any]]] = {}
        for d in docs:
            key = d.get("file_sha256") or f"{d['filename']}::{d['file_size']}"
            groups.setdefault(key, []).append(d)
        removed_ids: list[str] = []
        affected_batches: set[str] = set()
        for items in groups.values():
            if len(items) <= 1:
                continue
            rank = {"completed": 0, "processing": 1, "paused": 2, "queued": 3, "failed": 4}
            items_sorted = sorted(
                items,
                key=lambda x: (
                    rank.get(str(x.get("status")), 9),
                    -(x.get("processed_pages") or 0),
                    str(x.get("created_at") or ""),
                ),
            )
            keeper = items_sorted[0]
            for dup in items_sorted[1:]:
                if dup.get("status") in ("queued", "failed") and (dup.get("processed_pages") or 0) == 0:
                    removed_ids.append(dup["id"])
                    affected_batches.add(dup["batch_id"])
                elif keeper.get("status") == "completed" and dup.get("status") == "completed" and (dup.get("processed_pages") or 0) == (keeper.get("processed_pages") or 0):
                    # Keep the most complete/oldest completed one, avoid silent deletion of completed unless zero-page
                    continue
        if removed_ids:
            with self.connect() as conn:
                conn.executemany("DELETE FROM documents WHERE id = ?", [(rid,) for rid in removed_ids])
            for bid in affected_batches:
                self.recompute_batch(bid)
        return {"removed": len(removed_ids)}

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

    def _hydrate_doc(
        self, row: sqlite3.Row, fig_doc_ids: set[str] | None = None
    ) -> dict[str, Any]:
        d = dict(row)
        d["languages"] = json.loads(d.pop("languages_json") or "[]")
        d["metrics"] = json.loads(d.pop("metrics_json") or "{}")
        d.setdefault("country", "")
        d.setdefault("notes", "")
        d.setdefault("translation_status", "none")
        d.setdefault("translated_pages", 0)
        d.setdefault("translation_progress", 0.0)
        if d.get("translation_status") == "completed" and not d["translation_progress"]:
            d["translation_progress"] = 100.0
            d["translated_pages"] = d.get("page_count", 0)
        d["has_figures"] = d["id"] in fig_doc_ids if fig_doc_ids is not None else False
        d["thumbnail_url"] = (
            f"{settings.api_prefix}/documents/{d['id']}/thumbnail"
            if d.get("page_count", 0) > 0 or d["has_figures"]
            else ""
        )
        return d

    def _figure_doc_id_set(self, conn: sqlite3.Connection, doc_id: str | None = None) -> set[str]:
        if doc_id:
            row = conn.execute(
                "SELECT 1 FROM blocks WHERE document_id = ? AND COALESCE(image_path, '') != '' LIMIT 1",
                (doc_id,),
            ).fetchone()
            return {doc_id} if row else set()
        rows = conn.execute(
            "SELECT DISTINCT document_id FROM blocks WHERE COALESCE(image_path, '') != ''"
        ).fetchall()
        return {r["document_id"] for r in rows}

    def get_document(self, doc_id: str, owner_id: str | None = None) -> dict[str, Any] | None:
        with self.connect() as conn:
            if owner_id is not None:
                row = conn.execute("SELECT * FROM documents WHERE id = ? AND owner_id = ?", (doc_id, owner_id)).fetchone()
            else:
                row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
            if not row:
                return None
            fig_ids = self._figure_doc_id_set(conn, doc_id=doc_id)
            return self._hydrate_doc(row, fig_ids)

    def get_document_thumbnail_source(self, doc_id: str, owner_id: str | None = None) -> str:
        """Return cropped figure image path if available, otherwise page 0 original image."""
        if owner_id is not None and not self.get_document(doc_id, owner_id=owner_id):
            return ""
        with self.connect() as conn:
            blk = conn.execute(
                """
                SELECT image_path FROM blocks
                WHERE document_id = ? AND COALESCE(image_path, '') != ''
                ORDER BY page_index ASC, block_order ASC
                LIMIT 1
                """,
                (doc_id,),
            ).fetchone()
            if blk and blk["image_path"]:
                return str(blk["image_path"])
            page = conn.execute(
                "SELECT original_image_path FROM pages WHERE document_id = ? ORDER BY page_index ASC LIMIT 1",
                (doc_id,),
            ).fetchone()
            if page and page["original_image_path"]:
                return str(page["original_image_path"])
        return ""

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
        owner_id: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if owner_id is not None:
            clauses.append("owner_id = ?")
            params.append(owner_id)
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
            fig_ids = self._figure_doc_id_set(conn)
            docs = [self._hydrate_doc(r, fig_ids) for r in rows]
        if language:
            docs = [
                d
                for d in docs
                if d.get("primary_language") == language
                or any(l.get("code") == language for l in d.get("languages", []))
            ]
        return docs

    def delete_document(self, doc_id: str, owner_id: str | None = None) -> dict[str, Any] | None:
        doc = self.get_document(doc_id, owner_id=owner_id)
        if not doc:
            return None
        with self.connect() as conn:
            conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        self.recompute_batch(doc["batch_id"])
        return doc

    # --- Page & Block helpers ---
    def get_completed_page_indices(self, doc_id: str) -> set[int]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT page_index FROM pages WHERE document_id = ? AND status = 'completed'",
                (doc_id,),
            ).fetchall()
            return {int(r["page_index"]) for r in rows}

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
        owner_id: str | None = None,
    ) -> list[dict[str, Any]]:
        docs = self.list_documents(
            language=language,
            country=country,
            date_from=date_from,
            date_to=date_to,
            owner_id=owner_id,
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
        out = [dict(r) for r in rows]
        if scope == "page":
            out.sort(key=lambda r: int(r["ref_key"]) if str(r.get("ref_key", "")).isdigit() else 0)
        elif scope is None and out:
            scope_rank = {"document": 0, "section": 1, "page": 2}
            out.sort(
                key=lambda r: (
                    scope_rank.get(str(r.get("scope", "")), 9),
                    int(r["ref_key"]) if str(r.get("ref_key", "")).isdigit() else 0,
                )
            )
        return out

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

    # --- App Settings ---
    def get_setting(self, key: str, default: str = "") -> str:
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, value, now),
            )

    # --- AI API Profiles (ccswitch-style) ---
    @staticmethod
    def _mask_key(key: str) -> str:
        k = (key or "").strip()
        if not k:
            return ""
        if len(k) <= 8:
            return "*" * len(k)
        return f"{k[:4]}••••{k[-4:]}"

    def _hydrate_profile(self, row: sqlite3.Row, active_id: str) -> dict[str, Any]:
        d = dict(row)
        raw_key = d.pop("api_key", "") or ""
        d["api_key_masked"] = self._mask_key(raw_key)
        d["has_api_key"] = bool(raw_key)
        d["is_active"] = d["id"] == active_id
        return d

    def list_ai_profiles(self) -> list[dict[str, Any]]:
        active_id = self.get_setting("active_ai_profile_id", "local")
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM ai_profiles ORDER BY updated_at DESC").fetchall()
            return [self._hydrate_profile(r, active_id) for r in rows]

    def get_ai_profile_raw(self, profile_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM ai_profiles WHERE id = ?", (profile_id,)).fetchone()
            return dict(row) if row else None

    def upsert_ai_profile(
        self,
        profile_id: str,
        name: str,
        provider_type: str,
        base_url: str,
        api_key: str,
        model_name: str,
        description: str = "",
    ) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as conn:
            existing = conn.execute("SELECT api_key, created_at FROM ai_profiles WHERE id = ?", (profile_id,)).fetchone()
            final_key = api_key if api_key.strip() else (existing["api_key"] if existing else "")
            created_at = existing["created_at"] if existing else now
            conn.execute(
                """
                INSERT INTO ai_profiles (
                    id, name, provider_type, base_url, api_key, model_name, description,
                    last_status, last_error, last_latency_ms, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'unknown', '', 0, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    provider_type = excluded.provider_type,
                    base_url = excluded.base_url,
                    api_key = excluded.api_key,
                    model_name = excluded.model_name,
                    description = excluded.description,
                    updated_at = excluded.updated_at
                """,
                (
                    profile_id,
                    name.strip(),
                    provider_type.strip() or "openai",
                    base_url.strip().rstrip("/"),
                    final_key.strip(),
                    model_name.strip(),
                    description.strip(),
                    created_at,
                    now,
                ),
            )
            active_id = self.get_setting("active_ai_profile_id", "local")
            row = conn.execute("SELECT * FROM ai_profiles WHERE id = ?", (profile_id,)).fetchone()
            assert row is not None
            return self._hydrate_profile(row, active_id)

    def update_ai_profile_test_status(
        self, profile_id: str, status: str, error_msg: str, latency_ms: int
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE ai_profiles
                SET last_status = ?, last_error = ?, last_latency_ms = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, error_msg[:500], int(latency_ms), utc_now(), profile_id),
            )

    def delete_ai_profile(self, profile_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM ai_profiles WHERE id = ?", (profile_id,))
        if self.get_setting("active_ai_profile_id", "local") == profile_id:
            self.set_setting("active_ai_profile_id", "local")
        return cur.rowcount > 0

    # --- Global RAG Messages, Settings & Multi-Doc Corpus ---
    def get_rag_settings(self, user_id: str | None = None) -> dict[str, Any]:
        defaults: dict[str, Any] = {
            "top_k": 24,
            "max_per_doc": 3,
            "min_similarity": 0.08,
            "max_tokens": 6144,
            "temperature": 0.25,
            "detail_level": "comprehensive",
            "cross_lingual_expand": True,
            "include_bilingual_evidence": True,
            "show_evidence_process": True,
            "show_agent_thinking": True,
            "agent_multi_round": True,
            "enable_memory": True,
            "memory_turns": 6,
            "include_images": True,
            "use_graph_rag": True,
            "kg_mode": "auto",
            "map_mode": "auto",
        }
        raw = self.get_setting(f"rag_settings_json:{user_id}", "") if user_id else ""
        if not raw:
            raw = self.get_setting("rag_settings_json", "")
        if raw:
            try:
                loaded = json.loads(raw)
                if isinstance(loaded, dict):
                    defaults.update({k: loaded[k] for k in defaults if k in loaded})
            except json.JSONDecodeError:
                pass
        return defaults

    def save_rag_settings(self, cfg: dict[str, Any], user_id: str | None = None) -> dict[str, Any]:
        cur = self.get_rag_settings(user_id=user_id)
        for k in cur:
            if k in cfg and cfg[k] is not None:
                cur[k] = cfg[k]
        key = f"rag_settings_json:{user_id}" if user_id else "rag_settings_json"
        self.set_setting(key, json.dumps(cur, ensure_ascii=False))
        return cur

    def list_rag_sessions(self, owner_id: str | None = None) -> list[dict[str, Any]]:
        where_clause = "WHERE s.owner_id = ?" if owner_id is not None else ""
        args: tuple[Any, ...] = (owner_id,) if owner_id is not None else ()
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT s.*,
                       COUNT(m.id) AS message_count,
                       COALESCE(
                           (SELECT m2.content FROM rag_messages m2
                            WHERE m2.session_id = s.id AND m2.role = 'user'
                            ORDER BY m2.created_at DESC LIMIT 1),
                           ''
                       ) AS preview
                FROM rag_sessions s
                LEFT JOIN rag_messages m ON m.session_id = s.id
                {where_clause}
                GROUP BY s.id
                ORDER BY s.updated_at DESC
                """,
                args,
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["document_ids"] = json.loads(d.pop("doc_ids_json") or "[]")
            d["preview"] = str(d.get("preview") or "")[:72]
            out.append(d)
        return out

    def get_rag_session(self, session_id: str, owner_id: str | None = None) -> dict[str, Any] | None:
        with self.connect() as conn:
            if owner_id is not None:
                row = conn.execute(
                    "SELECT * FROM rag_sessions WHERE id = ? AND owner_id = ?", (session_id, owner_id)
                ).fetchone()
            else:
                row = conn.execute("SELECT * FROM rag_sessions WHERE id = ?", (session_id,)).fetchone()
            if not row:
                return None
            cnt = conn.execute("SELECT COUNT(*) AS c FROM rag_messages WHERE session_id = ?", (session_id,)).fetchone()["c"]
        d = dict(row)
        d["document_ids"] = json.loads(d.pop("doc_ids_json") or "[]")
        d["message_count"] = cnt
        d["preview"] = ""
        return d

    def create_rag_session(
        self,
        session_id: str,
        title: str = "新对话",
        scope_mode: str = "all",
        document_ids: list[str] | None = None,
        owner_id: str = "",
    ) -> dict[str, Any]:
        now = utc_now()
        doc_ids = document_ids or []
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO rag_sessions (id, owner_id, title, scope_mode, doc_ids_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (session_id, owner_id, (title or "新对话").strip()[:60], scope_mode, json.dumps(doc_ids, ensure_ascii=False), now, now),
            )
        return {
            "id": session_id,
            "owner_id": owner_id,
            "title": (title or "新对话").strip()[:60],
            "scope_mode": scope_mode,
            "document_ids": doc_ids,
            "message_count": 0,
            "preview": "",
            "created_at": now,
            "updated_at": now,
        }

    def rename_rag_session(self, session_id: str, title: str, owner_id: str | None = None) -> dict[str, Any] | None:
        clean_title = (title or "").strip()[:60]
        if not clean_title:
            return self.get_rag_session(session_id, owner_id=owner_id)
        now = utc_now()
        with self.connect() as conn:
            if owner_id is not None:
                conn.execute(
                    "UPDATE rag_sessions SET title = ?, updated_at = ? WHERE id = ? AND owner_id = ?",
                    (clean_title, now, session_id, owner_id),
                )
            else:
                conn.execute(
                    "UPDATE rag_sessions SET title = ?, updated_at = ? WHERE id = ?",
                    (clean_title, now, session_id),
                )
        return self.get_rag_session(session_id, owner_id=owner_id)

    def touch_rag_session(
        self,
        session_id: str,
        title_if_default: str | None = None,
        scope_mode: str | None = None,
        document_ids: list[str] | None = None,
        owner_id: str = "",
    ) -> None:
        now = utc_now()
        with self.connect() as conn:
            if owner_id:
                row = conn.execute(
                    "SELECT title FROM rag_sessions WHERE id = ? AND owner_id = ?", (session_id, owner_id)
                ).fetchone()
            else:
                row = conn.execute("SELECT title FROM rag_sessions WHERE id = ?", (session_id,)).fetchone()
            if not row:
                self.create_rag_session(
                    session_id,
                    title=(title_if_default or "新对话")[:42],
                    scope_mode=scope_mode or "all",
                    document_ids=document_ids,
                    owner_id=owner_id,
                )
                return
            sets = ["updated_at = ?"]
            vals: list[Any] = [now]
            if title_if_default and row["title"] in ("新对话", "New Chat", ""):
                sets.append("title = ?")
                vals.append(title_if_default.strip()[:42])
            if scope_mode is not None:
                sets.append("scope_mode = ?")
                vals.append(scope_mode)
            if document_ids is not None:
                sets.append("doc_ids_json = ?")
                vals.append(json.dumps(document_ids, ensure_ascii=False))
            vals.append(session_id)
            conn.execute(f"UPDATE rag_sessions SET {', '.join(sets)} WHERE id = ?", vals)

    def delete_rag_session(self, session_id: str, owner_id: str | None = None) -> bool:
        with self.connect() as conn:
            if owner_id is not None:
                row = conn.execute(
                    "SELECT id FROM rag_sessions WHERE id = ? AND owner_id = ?", (session_id, owner_id)
                ).fetchone()
                if not row:
                    return False
                conn.execute("DELETE FROM rag_messages WHERE session_id = ? AND owner_id = ?", (session_id, owner_id))
                cur = conn.execute("DELETE FROM rag_sessions WHERE id = ? AND owner_id = ?", (session_id, owner_id))
            else:
                conn.execute("DELETE FROM rag_messages WHERE session_id = ?", (session_id,))
                cur = conn.execute("DELETE FROM rag_sessions WHERE id = ?", (session_id,))
        return cur.rowcount > 0

    def add_rag_message(
        self,
        msg_id: str,
        role: str,
        content: str,
        scope_mode: str,
        document_ids: list[str],
        citations: list[dict[str, Any]],
        model_label: str = "",
        rag_trace: dict[str, Any] | None = None,
        session_id: str = "",
        attachments: list[dict[str, Any]] | None = None,
        owner_id: str = "",
    ) -> dict[str, Any]:
        now = utc_now()
        trace_obj = rag_trace or {}
        att_list = attachments or []
        if session_id:
            self.touch_rag_session(
                session_id,
                title_if_default=content if role == "user" else None,
                scope_mode=scope_mode,
                document_ids=document_ids,
                owner_id=owner_id,
            )
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO rag_messages (
                    id, session_id, owner_id, role, content, scope_mode, doc_ids_json, citations_json, rag_trace_json, attachments_json, model_label, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    msg_id,
                    session_id,
                    owner_id,
                    role,
                    content,
                    scope_mode,
                    json.dumps(document_ids, ensure_ascii=False),
                    json.dumps(citations, ensure_ascii=False),
                    json.dumps(trace_obj, ensure_ascii=False),
                    json.dumps(att_list, ensure_ascii=False),
                    model_label,
                    now,
                ),
            )
        return {
            "id": msg_id,
            "session_id": session_id,
            "owner_id": owner_id,
            "role": role,
            "content": content,
            "scope_mode": scope_mode,
            "document_ids": document_ids,
            "citations": citations,
            "rag_trace": trace_obj,
            "attachments": att_list,
            "model_label": model_label,
            "created_at": now,
        }

    def list_rag_messages(
        self, session_id: str | None = None, limit: int = 120, owner_id: str | None = None
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if owner_id is not None:
            clauses.append("owner_id = ?")
            params.append(owner_id)
        if session_id:
            clauses.append("session_id = ?")
            params.append(session_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM rag_messages {where} ORDER BY created_at ASC LIMIT ?",
                params,
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["document_ids"] = json.loads(d.pop("doc_ids_json") or "[]")
            d["citations"] = json.loads(d.pop("citations_json") or "[]")
            d["rag_trace"] = json.loads(d.pop("rag_trace_json", "{}") or "{}")
            d["attachments"] = json.loads(d.pop("attachments_json", "[]") or "[]")
            d.setdefault("session_id", "")
            out.append(d)
        return out

    def clear_rag_messages(self, session_id: str | None = None, owner_id: str | None = None) -> None:
        clauses: list[str] = []
        params: list[Any] = []
        if owner_id is not None:
            clauses.append("owner_id = ?")
            params.append(owner_id)
        if session_id:
            clauses.append("session_id = ?")
            params.append(session_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.connect() as conn:
            conn.execute(f"DELETE FROM rag_messages {where}", params)

    def query_rag_corpus(
        self, document_ids: list[str] | None = None, owner_id: str | None = None
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Load strictly user-owned documents + blocks (including figure image_path) for scoped RAG."""
        with self.connect() as conn:
            owner_sql = " AND owner_id = ?" if owner_id is not None else ""
            owner_arg: tuple[Any, ...] = (owner_id,) if owner_id is not None else ()
            if document_ids:
                placeholders = ",".join("?" for _ in document_ids)
                doc_rows = conn.execute(
                    f"SELECT id, filename, category, country, notes, primary_language, page_count FROM documents WHERE id IN ({placeholders}){owner_sql}",
                    (*document_ids, *owner_arg),
                ).fetchall()
            else:
                doc_rows = conn.execute(
                    f"SELECT id, filename, category, country, notes, primary_language, page_count FROM documents WHERE status = 'completed'{owner_sql}",
                    owner_arg,
                ).fetchall()

            allowed_ids = [str(dr["id"]) for dr in doc_rows]
            if not allowed_ids:
                return [], []
            ph_allowed = ",".join("?" for _ in allowed_ids)
            blk_rows = conn.execute(
                f"""
                SELECT id, document_id, page_index, block_order, block_label,
                       language_code, language_name, content, edited_content, translated_content, image_path
                FROM blocks
                WHERE document_id IN ({ph_allowed})
                ORDER BY document_id, page_index ASC, block_order ASC
                """,
                allowed_ids,
            ).fetchall()
            sum_rows = conn.execute(
                f"SELECT document_id, content FROM summaries WHERE scope = 'document' AND document_id IN ({ph_allowed})",
                allowed_ids,
            ).fetchall()
        sum_map: dict[str, str] = {}
        for sr in sum_rows:
            sum_map.setdefault(sr["document_id"], sr["content"] or "")
        docs_out: list[dict[str, Any]] = []
        for dr in doc_rows:
            d = dict(dr)
            d["doc_summary"] = sum_map.get(d["id"], "")
            docs_out.append(d)
        return docs_out, [dict(r) for r in blk_rows]

    # --- Geocoding Cache & Per-Document Geo Map Storage ---
    def get_geo_cache(self, query_key: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT modern_name, lat, lng, country, admin_level, source FROM geo_cache WHERE query_key = ?",
                (query_key.strip().lower(),),
            ).fetchone()
            return dict(row) if row else None

    def set_geo_cache(self, query_key: str, raw_name: str, data: dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO geo_cache (query_key, name, modern_name, lat, lng, country, admin_level, source, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(query_key) DO UPDATE SET
                    modern_name = excluded.modern_name,
                    lat = excluded.lat,
                    lng = excluded.lng,
                    country = excluded.country,
                    admin_level = excluded.admin_level,
                    source = excluded.source,
                    updated_at = excluded.updated_at
                """,
                (
                    query_key.strip().lower(),
                    raw_name[:120],
                    str(data.get("modern_name") or "")[:120],
                    float(data["lat"]),
                    float(data["lng"]),
                    str(data.get("country") or "")[:60],
                    str(data.get("admin_level") or "")[:40],
                    str(data.get("source") or "OSM地理编码")[:40],
                    utc_now(),
                ),
            )

    def get_document_geo_map(self, document_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT map_json FROM document_geo_maps WHERE document_id = ?",
                (document_id,),
            ).fetchone()
        if not row or not row["map_json"]:
            return None
        try:
            data = json.loads(row["map_json"])
            return data if isinstance(data, dict) else None
        except json.JSONDecodeError:
            return None

    def save_document_geo_map(self, document_id: str, geo_map: dict[str, Any]) -> dict[str, Any]:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO document_geo_maps (document_id, map_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(document_id) DO UPDATE SET
                    map_json = excluded.map_json,
                    updated_at = excluded.updated_at
                """,
                (document_id, json.dumps(geo_map, ensure_ascii=False), utc_now()),
            )
        return geo_map

    def get_library_geo_atlas(self, owner_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT atlas_json FROM library_geo_atlases WHERE owner_id = ?",
                (owner_id,),
            ).fetchone()
        if not row or not row["atlas_json"]:
            return None
        try:
            data = json.loads(row["atlas_json"])
            return data if isinstance(data, dict) else None
        except json.JSONDecodeError:
            return None

    def save_library_geo_atlas(self, owner_id: str, atlas: dict[str, Any]) -> dict[str, Any]:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO library_geo_atlases (owner_id, atlas_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(owner_id) DO UPDATE SET
                    atlas_json = excluded.atlas_json,
                    updated_at = excluded.updated_at
                """,
                (owner_id, json.dumps(atlas, ensure_ascii=False), utc_now()),
            )
        return atlas

    # --- Domain Ontology & Persistent Knowledge Graph Storage (Global + Per-Document) ---
    def get_library_ontology(self, owner_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT ontology_json FROM library_ontologies WHERE owner_id = ?",
                (owner_id,),
            ).fetchone()
        if not row or not row["ontology_json"]:
            return None
        try:
            data = json.loads(row["ontology_json"])
            return data if isinstance(data, dict) else None
        except json.JSONDecodeError:
            return None

    def save_library_ontology(self, owner_id: str, ontology: dict[str, Any]) -> dict[str, Any]:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO library_ontologies (owner_id, ontology_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(owner_id) DO UPDATE SET
                    ontology_json = excluded.ontology_json,
                    updated_at = excluded.updated_at
                """,
                (owner_id, json.dumps(ontology, ensure_ascii=False), utc_now()),
            )
        return ontology

    def get_library_knowledge_graph(self, owner_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT graph_json FROM library_knowledge_graphs WHERE owner_id = ?",
                (owner_id,),
            ).fetchone()
        if not row or not row["graph_json"]:
            return None
        try:
            data = json.loads(row["graph_json"])
            return data if isinstance(data, dict) else None
        except json.JSONDecodeError:
            return None

    def save_library_knowledge_graph(self, owner_id: str, graph: dict[str, Any]) -> dict[str, Any]:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO library_knowledge_graphs (owner_id, graph_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(owner_id) DO UPDATE SET
                    graph_json = excluded.graph_json,
                    updated_at = excluded.updated_at
                """,
                (owner_id, json.dumps(graph, ensure_ascii=False), utc_now()),
            )
        return graph

    def get_document_knowledge_graph(self, document_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT content_hash, graph_json FROM document_knowledge_graphs WHERE document_id = ?",
                (document_id,),
            ).fetchone()
        if not row or not row["graph_json"]:
            return None
        try:
            data = json.loads(row["graph_json"])
            if isinstance(data, dict):
                data.setdefault("content_hash", row["content_hash"] or "")
                return data
            return None
        except json.JSONDecodeError:
            return None

    def save_document_knowledge_graph(
        self, document_id: str, graph: dict[str, Any], content_hash: str = ""
    ) -> dict[str, Any]:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO document_knowledge_graphs (document_id, content_hash, graph_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(document_id) DO UPDATE SET
                    content_hash = excluded.content_hash,
                    graph_json = excluded.graph_json,
                    updated_at = excluded.updated_at
                """,
                (document_id, content_hash, json.dumps(graph, ensure_ascii=False), utc_now()),
            )
        return graph


    def get_liaozhai_dataset(self, owner_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT source_filename, rows_json, updated_at FROM liaozhai_map_datasets WHERE owner_id = ?",
                (owner_id,),
            ).fetchone()
        if not row or not row["rows_json"]:
            return None
        try:
            rows = json.loads(row["rows_json"])
            if not isinstance(rows, list):
                return None
            return {
                "source_filename": row["source_filename"] or "",
                "rows": rows,
                "updated_at": row["updated_at"] or "",
            }
        except json.JSONDecodeError:
            return None

    def save_liaozhai_dataset(
        self, owner_id: str, source_filename: str, rows: list[dict[str, Any]]
    ) -> dict[str, Any]:
        updated = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO liaozhai_map_datasets (owner_id, source_filename, rows_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(owner_id) DO UPDATE SET
                    source_filename = excluded.source_filename,
                    rows_json = excluded.rows_json,
                    updated_at = excluded.updated_at
                """,
                (owner_id, source_filename, json.dumps(rows, ensure_ascii=False), updated),
            )
        return {
            "source_filename": source_filename,
            "rows": rows,
            "updated_at": updated,
        }

    def delete_liaozhai_dataset(self, owner_id: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "DELETE FROM liaozhai_map_datasets WHERE owner_id = ?",
                (owner_id,),
            )


db = Database()
