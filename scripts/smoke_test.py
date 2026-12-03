"""End-to-end multilingual & Khmer OCR smoke test for LanOCR platform."""
from __future__ import annotations

import io
import sys
import time
import urllib.request
import json
from pathlib import Path

import httpx


def main(base_url: str) -> None:
    client = httpx.Client(base_url=base_url, timeout=120.0)

    # 1. Health check
    health = client.get("/api/system/health").json()
    print("Health:", json.dumps(health, ensure_ascii=False))
    assert health["status"] == "ok"
    assert health["vllm_connected"] is True, "vLLM server is not connected!"

    # 2. Upload test samples generated on server / local if provided
    sample_paths = [Path(p) for p in sys.argv[2:]]
    if not sample_paths:
        print("No sample files passed; health check passed.")
        return

    files = [("files", (p.name, p.read_bytes(), "application/octet-stream")) for p in sample_paths]
    resp = client.post(
        "/api/documents/upload",
        files=files,
        data={"preprocess_mode": "auto", "category": "多语种测试"},
    )
    resp.raise_for_status()
    batch = resp.json()
    doc_ids = [d["id"] for d in batch["documents"]]
    print("Uploaded batch:", batch["id"], "docs:", doc_ids)

    # 3. Poll until all docs complete
    deadline = time.time() + 180
    while time.time() < deadline:
        docs = [client.get(f"/api/documents/{did}").json() for did in doc_ids]
        summary = [(d["filename"], d["status"], d["stage"], d["progress"]) for d in docs]
        print("Progress:", summary)
        if all(d["status"] in ("completed", "failed") for d in docs):
            break
        time.sleep(2.0)

    # 4. Verify results, languages, and dual-layout exports
    for did in doc_ids:
        detail = client.get(f"/api/documents/{did}").json()
        assert detail["status"] == "completed", f"Doc failed: {detail['error_message']}"
        print(
            f"Completed {detail['filename']}: pages={detail['page_count']}, "
            f"quality={detail['detected_quality']}, langs={detail['languages']}"
        )
        for layout in ("original", "reading"):
            for fmt in ("docx", "pdf", "md", "html", "txt", "json"):
                r = client.get(
                    f"/api/exports/document/{did}",
                    params={"format": fmt, "layout": layout, "include_language_tags": "true"},
                )
                assert r.status_code == 200 and len(r.content) > 100, f"Export failed: {layout}/{fmt}"
        print(f"All 12 dual-layout exports verified for {detail['filename']}!")


if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else "http://10.206.58.217:13002"
    main(url)
