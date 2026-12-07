from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


PreprocessMode = Literal["auto", "photo", "scan", "electronic", "none"]
ExportFormat = Literal["docx", "pdf", "md", "html", "txt", "json"]
ExportLayout = Literal["original", "reading"]
ExportSection = Literal["ocr", "translation", "summary", "chat"]
SummaryScope = Literal["document", "page", "section"]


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
    translated_content: str = ""
    image_url: str = ""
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
    translated_markdown: str = ""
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
    country: str = ""
    notes: str = ""
    thumbnail_url: str = ""
    has_figures: bool = False
    preprocess_mode: str
    detected_quality: str
    status: str
    stage: str
    progress: float
    page_count: int
    processed_pages: int
    primary_language: str = ""
    languages: list[LanguageTag] = Field(default_factory=list)
    translation_status: str = "none"
    translated_pages: int = 0
    translation_progress: float = 0.0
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
    created_docs: int = 0
    skipped_existing_docs: int = 0
    resumed_docs: int = 0


class UpdateBlockRequest(BaseModel):
    edited_content: str | None = None
    translated_content: str | None = None


class UpdateDocumentMetaRequest(BaseModel):
    filename: str | None = None
    category: str | None = None
    country: str | None = None
    notes: str | None = None
    preprocess_mode: PreprocessMode | None = None


class BatchExportRequest(BaseModel):
    document_ids: list[str]
    format: ExportFormat = "docx"
    layout: ExportLayout = "reading"
    sections: list[ExportSection] = Field(default_factory=lambda: ["ocr", "translation", "summary", "chat"])
    include_language_tags: bool = False
    include_original_images: bool = False


class SearchHit(BaseModel):
    document_id: str
    filename: str
    primary_language: str = ""
    country: str = ""
    created_at: str = ""
    page_index: int
    block_id: str
    block_label: str
    snippet: str
    translated_snippet: str = ""


class DocumentSearchHit(BaseModel):
    block_id: str
    page_index: int
    block_order: int
    block_label: str
    snippet: str
    translated_snippet: str = ""


class SummaryOut(BaseModel):
    id: str
    document_id: str
    scope: str
    ref_key: str
    title: str
    content: str
    created_at: str


class SummaryRequest(BaseModel):
    scope: SummaryScope = "document"
    force: bool = False


class ChatRequest(BaseModel):
    question: str


class ChatMessageOut(BaseModel):
    id: str
    document_id: str
    role: str
    content: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    created_at: str


class SystemStatus(BaseModel):
    status: str
    model_name: str
    pipeline_version: str
    vllm_connected: bool
    vllm_models: list[str] = Field(default_factory=list)
    llm_connected: bool = False
    llm_model: str = ""
    translate_model: str = ""
    active_ai_profile_id: str = "local"
    active_ai_label: str = ""
    paddle_cuda: bool = False
    vram_sleeping: bool = False
    auto_release_vram: bool = True
    vram_idle_seconds: int = 180
    preprocess_processes: int
    ocr_workers: int
    pipeline_pool_size: int = 1
    vl_rec_max_concurrency: int
    active_jobs: int
    total_documents: int


class AIProfilePayload(BaseModel):
    name: str
    provider_type: str = "openai"
    base_url: str
    api_key: str = ""
    model_name: str
    description: str = ""


class AIProfileOut(BaseModel):
    id: str
    name: str
    provider_type: str = "openai"
    base_url: str
    api_key_masked: str = ""
    has_api_key: bool = False
    model_name: str
    description: str = ""
    last_status: str = "unknown"
    last_error: str = ""
    last_latency_ms: int = 0
    is_active: bool = False
    created_at: str = ""
    updated_at: str = ""


class AIProfileTestRequest(BaseModel):
    base_url: str
    api_key: str = ""
    model_name: str


class AIProfileTestResult(BaseModel):
    ok: bool
    status_code: int = 0
    latency_ms: int = 0
    stage: str = ""
    summary: str = ""
    diagnostic_detail: str = ""
    available_models: list[str] = Field(default_factory=list)


class RagSettingsPayload(BaseModel):
    top_k: int = Field(default=24, ge=4, le=60)
    max_per_doc: int = Field(default=3, ge=1, le=12)
    min_similarity: float = Field(default=0.08, ge=0.0, le=0.95)
    max_tokens: int = Field(default=6144, ge=512, le=16384)
    temperature: float = Field(default=0.25, ge=0.0, le=1.5)
    detail_level: Literal["comprehensive", "standard", "academic"] = "comprehensive"
    cross_lingual_expand: bool = True
    include_bilingual_evidence: bool = True
    show_evidence_process: bool = True
    show_agent_thinking: bool = True
    agent_multi_round: bool = True
    enable_memory: bool = True
    memory_turns: int = Field(default=6, ge=0, le=20)
    include_images: bool = True
    use_graph_rag: bool = True
    kg_mode: Literal["auto", "always", "off"] = "auto"
    map_mode: Literal["auto", "always", "off"] = "auto"


class RagSessionCreate(BaseModel):
    title: str = "新对话"
    scope_mode: Literal["all", "selected", "current"] = "all"
    document_ids: list[str] = Field(default_factory=list)


class RagSessionUpdate(BaseModel):
    title: str


class RagSessionOut(BaseModel):
    id: str
    title: str
    scope_mode: str = "all"
    document_ids: list[str] = Field(default_factory=list)
    message_count: int = 0
    preview: str = ""
    created_at: str
    updated_at: str


class GlobalRagRequest(BaseModel):
    question: str
    session_id: str = ""
    scope_mode: Literal["all", "selected", "current"] = "all"
    document_ids: list[str] = Field(default_factory=list)
    attachments: list[dict[str, Any]] = Field(default_factory=list)
    rag_settings: RagSettingsPayload | None = None


class GlobalRagMessageOut(BaseModel):
    id: str
    session_id: str = ""
    role: str
    content: str
    scope_mode: str = "all"
    document_ids: list[str] = Field(default_factory=list)
    citations: list[dict[str, Any]] = Field(default_factory=list)
    rag_trace: dict[str, Any] = Field(default_factory=dict)
    attachments: list[dict[str, Any]] = Field(default_factory=list)
    model_label: str = ""
    created_at: str


class AppPrefsUpdate(BaseModel):
    active_ai_profile_id: str | None = None
    auto_release_vram: bool | None = None
    vram_idle_seconds: int | None = None


class VramReleaseOut(BaseModel):
    released: bool
    pipelines_freed: int = 0
    vllm_slept: bool = False
    ollama_unloaded: bool = False
    message: str = ""


class GpuProcessInfo(BaseModel):
    scope: str
    component: str
    container: str
    model: str = ""
    pid: int = 0
    process_name: str = ""
    memory_mb: int = 0
    status: str = ""
    releasable: bool = False


class VramOverviewOut(BaseModel):
    gpu_name: str = ""
    gpu_used_mb: int = 0
    gpu_total_mb: int = 0
    gpu_free_mb: int = 0
    gpu_util_pct: int = 0
    project_used_mb: int = 0
    vllm_running: bool = False
    processes: list[GpuProcessInfo] = Field(default_factory=list)


class SystemLogEntry(BaseModel):
    seq: int
    timestamp: str
    level: str
    logger: str
    message: str


class OntologyEntityType(BaseModel):
    name: str
    description: str = ""
    color: str = "#4f46e5"
    aliases: list[str] = Field(default_factory=list)


class OntologyRelationType(BaseModel):
    name: str
    description: str = ""
    source_types: list[str] = Field(default_factory=list)
    target_types: list[str] = Field(default_factory=list)


class OntologyPayload(BaseModel):
    title: str = "知识库领域本体模型"
    domain_summary: str = ""
    version: int = 1
    entity_types: list[OntologyEntityType] = Field(default_factory=list)
    relation_types: list[OntologyRelationType] = Field(default_factory=list)


class LibraryKgSyncRequest(BaseModel):
    mode: Literal["incremental", "rebuild"] = "incremental"
    evolve_ontology: bool = True
    max_docs: int = Field(default=60, ge=1, le=300)


class TaskLogRecord(BaseModel):
    id: str
    filename: str
    status: str
    stage: str = ""
    page_count: int = 0
    processed_pages: int = 0
    translation_status: str = "none"
    error_message: str = ""
    updated_at: str = ""


class SystemLogsOut(BaseModel):
    entries: list[SystemLogEntry] = Field(default_factory=list)
    total_buffered: int = 0
    task_records: list[TaskLogRecord] = Field(default_factory=list)
