from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "文澜智析 · 多语种文档平台"
    api_prefix: str = "/api"
    debug: bool = False

    # Storage paths
    data_dir: Path = Path("/data/lanocr")
    upload_dir: Path = Path("/data/lanocr/uploads")
    work_dir: Path = Path("/data/lanocr/work")
    export_dir: Path = Path("/data/lanocr/exports")
    db_path: Path = Path("/data/lanocr/lanocr.db")

    # Concurrency settings (multi-process preprocessing + multi-thread OCR dispatch)
    preprocess_processes: int = 24
    ocr_workers: int = 12
    pipeline_pool_size: int = 2
    vl_rec_max_concurrency: int = 64

    # PaddleOCR-VL-1.8 settings
    ocr_engine_mode: str = "paddleocr_vl_1_8"  # paddleocr_vl_1_8 | vllm_direct
    paddle_pipeline_version: str = "v1.8"
    vl_rec_backend: str = "vllm-server"
    vl_rec_server_url: str = "http://paddleocr-vl-vllm:8118/v1"
    vl_rec_api_model_name: str = "PaddleOCR-VL-1.8-0.9B"
    vl_rec_api_key: str = "EMPTY"
    use_layout_deform: bool = False
    use_chart_recognition: bool = False
    use_seal_recognition: bool = True
    use_doc_orientation_classify: bool = False
    use_doc_unwarping: bool = False
    ocr_batch_size: int = 8

    # Local LLM & Multilingual Translation settings
    llm_base_url: str = "http://lanocr-llm:11434/v1"
    llm_model: str = "qwen3:4b-instruct-2507-q4_K_M"
    local_translate_model: str = "hy-mt1.5:7b"
    llm_api_key: str = "ollama"
    llm_keep_alive: str = "2m"
    vram_idle_release_seconds: int = 180
    auto_translate_zh: bool = True
    translate_workers: int = 6

    # Rendering settings
    pdf_render_dpi: int = 200
    max_pages_per_doc: int = 200
    max_upload_mb: int = 150

    # Access password & Cloudflare tunnel
    access_password: str = ""
    cf_tunnel_token: str = ""

    def ensure_dirs(self) -> None:
        for path in (self.data_dir, self.upload_dir, self.work_dir, self.export_dir):
            path.mkdir(parents=True, exist_ok=True)


settings = Settings()
