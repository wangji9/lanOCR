from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


PreprocessMode = Literal["auto", "photo", "scan", "electronic", "none"]
ExportFormat = Literal["docx", "pdf", "md", "html", "txt", "json"]
ExportLayout = Literal["original", "reading"]


class LanguageTag(BaseModel):
    code: str
    name: str
    native: str
    ratio: float = 0.0
    char_count: int = 0


class BlockOut(BaseModel):
    id: str
    page_id: str
    document_id: str
    page_index: int
    block_order: int
    block_label: str
    bbox: list[float]
    polygon: list[list[float]] = Field(default_factory=list)
    content: str
    edited_content: str | None = None
    language_code: str = ""
    language_name: str = ""
    language_native: str = ""
    confidence: float = 1.0


class PageOut(BaseModel):
    id: str
    document_id: str
    page_index: int
    width: int
    height: int
    detected_quality: str
    preprocess_ops: list[str] = Field(default_factory=list)
    primary_language: str = ""
    languages: list[LanguageTag] = Field(default_factory=list)
    markdown_content: str = ""
    status: str = "completed"
    original_image_url: str = ""
    preprocessed_image_url: str = ""
    blocks: list[BlockOut] = Field(default_factory=list)


class DocumentSummary(BaseModel):
    id: str
    batch_id: str
    filename: str
    file_ext: str
    file_size: int
    category: str
    preprocess_mode: str
    detected_quality: str
    status: str
    stage: str
    progress: float
    page_count: int
    processed_pages: int
    primary_language: str = ""
    languages: list[LanguageTag] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    error_message: str = ""
    created_at: str
    updated_at: str


class DocumentDetail(DocumentSummary):
    pages: list[PageOut] = Field(default_factory=list)


class BatchOut(BaseModel):
    id: str
    name: str
    preprocess_mode: str
    status: str
    total_docs: int
    completed_docs: int
    failed_docs: int
    progress: float
    created_at: str
    updated_at: str
    documents: list[DocumentSummary] = Field(default_factory=list)


class UpdateBlockRequest(BaseModel):
    edited_content: str


class UpdateDocumentMetaRequest(BaseModel):
    category: str | None = None
    preprocess_mode: PreprocessMode | None = None


class BatchExportRequest(BaseModel):
    document_ids: list[str]
    format: ExportFormat = "docx"
    layout: ExportLayout = "reading"
    include_language_tags: bool = True
    include_original_images: bool = True


class SystemStatus(BaseModel):
    status: str
    model_name: str
    pipeline_version: str
    vllm_connected: bool
    vllm_models: list[str] = Field(default_factory=list)
    preprocess_processes: int
    ocr_workers: int
    pipeline_pool_size: int = 1
    vl_rec_max_concurrency: int
    active_jobs: int
    total_documents: int
