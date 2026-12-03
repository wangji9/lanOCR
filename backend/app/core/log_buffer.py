from __future__ import annotations

import logging
import threading
from collections import deque
from datetime import datetime
from typing import Any


class MemoryLogHandler(logging.Handler):
    """Thread-safe ring-buffer log handler capturing backend service logs and tracebacks."""

    def __init__(self, maxlen: int = 800) -> None:
        super().__init__()
        self._lock = threading.Lock()
        self._entries: deque[dict[str, Any]] = deque(maxlen=maxlen)
        self._seq = 0

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = record.getMessage()
            if record.exc_info:
                if not self.formatter:
                    self.setFormatter(logging.Formatter("%(message)s"))
                exc_txt = self.formatter.formatException(record.exc_info)
                if exc_txt:
                    msg = f"{msg}\n{exc_txt}"
            ts = datetime.fromtimestamp(record.created).strftime("%Y-%m-%d %H:%M:%S")
            with self._lock:
                self._seq += 1
                self._entries.append(
                    {
                        "seq": self._seq,
                        "timestamp": ts,
                        "level": record.levelname,
                        "logger": record.name,
                        "message": msg,
                    }
                )
        except Exception:
            self.handleError(record)

    def query(self, limit: int = 200, level: str = "ALL", q: str = "") -> tuple[list[dict[str, Any]], int]:
        lvl = (level or "ALL").upper()
        kw = (q or "").strip().lower()
        with self._lock:
            items = list(self._entries)
            total = len(items)
        if lvl != "ALL":
            if lvl == "WARN_PLUS":
                items = [e for e in items if e["level"] in ("WARNING", "ERROR", "CRITICAL")]
            else:
                items = [e for e in items if e["level"] == lvl]
        if kw:
            items = [
                e
                for e in items
                if kw in e["message"].lower() or kw in e["logger"].lower() or kw in e["level"].lower()
            ]
        return items[-max(1, min(limit, 800)) :], total

    def clear(self) -> int:
        with self._lock:
            n = len(self._entries)
            self._entries.clear()
            return n


log_buffer = MemoryLogHandler(maxlen=800)


def install_log_buffer() -> None:
    root = logging.getLogger()
    if log_buffer not in root.handlers:
        root.addHandler(log_buffer)
    for name in ("uvicorn.error", "lanocr.tasks", "lanocr.engine", "lanocr.ai"):
        lg = logging.getLogger(name)
        if not lg.propagate and log_buffer not in lg.handlers:
            lg.addHandler(log_buffer)
