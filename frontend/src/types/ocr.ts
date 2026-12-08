export type PreprocessMode = 'auto' | 'photo' | 'scan' | 'electronic' | 'none'
export type ExportFormat = 'docx' | 'pdf' | 'html' | 'md' | 'txt' | 'json'
export type ExportLayout = 'original' | 'reading'
export type ExportSection = 'ocr' | 'translation' | 'summary' | 'chat'
export type SummaryScope = 'document' | 'page' | 'section'

export interface LanguageTag {
  code: string
  name: string
  native: string
  ratio: number
  char_count: number
}

export interface BlockItem {
  id: string
  page_id: string
  document_id: string
  page_index: number
  block_order: number
  block_label: string
  bbox: number[]
  polygon: number[][]
  content: string
  edited_content: string | null
  translated_content: string
  language_code: string
  language_name: string
  language_native: string
  confidence: number
  image_url?: string
}

export interface PageItem {
  id: string
  document_id: string
  page_index: number
  width: number
  height: number
  detected_quality: string
  preprocess_ops: string[]
  primary_language: string
  languages: LanguageTag[]
  markdown_content: string
  translated_markdown: string
  status: string
  original_image_url: string
  preprocessed_image_url: string
  blocks: BlockItem[]
}

export interface DocumentSummary {
  id: string
  batch_id: string
  filename: string
  file_ext: string
  file_size: number
  category: string
  country: string
  notes: string
  thumbnail_url: string
  has_figures: boolean
  preprocess_mode: string
  detected_quality: string
  status: 'queued' | 'processing' | 'completed' | 'failed' | string
  stage: string
  progress: number
  page_count: number
  processed_pages: number
  primary_language: string
  languages: LanguageTag[]
  translation_status: 'none' | 'translating' | 'completed' | 'failed' | string
  translated_pages: number
  translation_progress: number
  metrics: {
    elapsed_seconds?: number
    pages_per_second?: number
    total_blocks?: number
  }
  error_message: string
  created_at: string
  updated_at: string
}

export interface DocumentDetail extends DocumentSummary {
  pages: PageItem[]
}

export interface BatchItem {
  id: string
  name: string
  preprocess_mode: string
  status: string
  total_docs: number
  completed_docs: number
  failed_docs: number
  progress: number
  created_at: string
  updated_at: string
  documents: DocumentSummary[]
  created_docs?: number
  skipped_existing_docs?: number
  resumed_docs?: number
}

export interface SearchHit {
  document_id: string
  filename: string
  primary_language: string
  country: string
  created_at: string
  page_index: number
  block_id: string
  block_label: string
  snippet: string
  translated_snippet: string
}

export interface DocumentSearchHit {
  block_id: string
  page_index: number
  block_order: number
  block_label: string
  snippet: string
  translated_snippet: string
}

export interface SummaryItem {
  id: string
  document_id: string
  scope: SummaryScope
  ref_key: string
  title: string
  content: string
  created_at: string
}

export interface ChatCitation {
  page_index: number
  page_number: number
  block_id: string
  excerpt: string
}

export interface ChatMessage {
  id: string
  document_id: string
  role: 'user' | 'assistant'
  content: string
  citations: ChatCitation[]
  created_at: string
}

export interface SystemStatus {
  status: string
  model_name: string
  pipeline_version: string
  vllm_connected: boolean
  vllm_models: string[]
  llm_connected: boolean
  llm_model: string
  translate_model: string
  active_ai_profile_id: string
  active_ai_label: string
  paddle_cuda: boolean
  vram_sleeping: boolean
  auto_release_vram: boolean
  vram_idle_seconds: number
  preprocess_processes: number
  ocr_workers: number
  pipeline_pool_size: number
  vl_rec_max_concurrency: number
  active_jobs: number
  total_documents: number
}

export interface AIProfile {
  id: string
  name: string
  provider_type: string
  base_url: string
  api_key_masked: string
  has_api_key: boolean
  model_name: string
  description: string
  last_status: string
  last_error: string
  last_latency_ms: number
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface AIProfileTestResult {
  ok: boolean
  status_code: number
  latency_ms: number
  stage: string
  summary: string
  diagnostic_detail: string
  available_models: string[]
}

export interface RagCitation {
  rank?: number
  document_id: string
  filename: string
  page_index: number
  page_number: number
  block_id: string
  similarity?: number
  score?: number
  language_name?: string
  matched_terms?: string[]
  zh_excerpt?: string
  orig_excerpt?: string
  excerpt: string
}

export interface RagSettings {
  top_k: number
  max_per_doc: number
  min_similarity: number
  max_tokens: number
  temperature: number
  detail_level: 'comprehensive' | 'standard' | 'academic'
  cross_lingual_expand: boolean
  include_bilingual_evidence: boolean
  show_evidence_process: boolean
  show_agent_thinking: boolean
  agent_multi_round: boolean
  enable_memory: boolean
  memory_turns: number
  include_images: boolean
  use_graph_rag: boolean
  kg_mode: 'auto' | 'always' | 'off'
  map_mode: 'auto' | 'always' | 'off'
}

export interface AgentStep {
  step: 'plan' | 'graphrag' | 'retrieve' | 'reflect' | 'synthesize' | 'kg' | string
  title: string
  status: 'running' | 'done' | string
  duration_ms?: number
  intent?: string
  thought?: string
  sub_queries?: string[]
  badges?: string[]
}

export interface RagRetrievedImage {
  rank: number
  kind: 'figure' | 'page' | string
  url: string
  document_id: string
  filename: string
  page_index: number
  page_number: number
  block_id: string
  caption: string
  similarity?: number
}

export interface KgEvidenceItem {
  document_id: string
  filename: string
  page_index: number
  page_number: number
  block_id: string
  excerpt: string
}

export interface KgNode {
  id: string
  label: string
  category: string
  weight?: number
  desc?: string
  aliases?: string[]
  document_ids?: string[]
  doc_count?: number
  evidences?: KgEvidenceItem[]
}

export interface KgEdge {
  id?: string
  source: string
  target: string
  relation: string
  weight?: number
  desc?: string
  document_ids?: string[]
  doc_count?: number
  evidences?: KgEvidenceItem[]
}

export interface KgDocumentEntry {
  id: string
  filename: string
  primary_language?: string
  triple_count: number
  entity_count: number
}

export interface KnowledgeGraphData {
  title: string
  summary?: string
  ontology_version?: number
  total_docs?: number
  synced_docs?: number
  pending_docs?: number
  nodes: KgNode[]
  edges: KgEdge[]
  documents?: KgDocumentEntry[]
}

export interface OntologyEntityType {
  name: string
  description: string
  color: string
  aliases: string[]
}

export interface OntologyRelationType {
  name: string
  description: string
  source_types: string[]
  target_types: string[]
}

export interface LibraryOntology {
  title: string
  domain_summary: string
  version: number
  entity_types: OntologyEntityType[]
  relation_types: OntologyRelationType[]
}

export type GeoStageType = 'origin' | 'translation' | 'diffusion' | 'mention'
export type GeoDimension = 'origin' | 'narrative' | 'evolution' | 'translation' | 'cultural'

export interface GeoEvidenceItem {
  document_id: string
  filename: string
  page_index: number
  page_number: number
  block_id: string
  excerpt: string
  orig_excerpt?: string
}

export interface GeoMapPoint {
  id: string
  name: string
  modern_name: string
  lat: number
  lng: number
  country?: string
  admin_level?: string
  category?: string
  stage_type?: GeoStageType | string
  dimension?: GeoDimension | string
  year?: number | null
  time_label?: string
  figures?: string[]
  event_summary?: string
  interpretation?: string
  confidence?: string
  source?: string
  context?: string
  evidences?: GeoEvidenceItem[]
  document_id?: string
  filename?: string
  page_index?: number
  page_number?: number
  block_id?: string
  excerpt?: string
  orig_excerpt?: string
}

export interface GeoMapRoute {
  from_id: string
  to_id: string
  order?: number
  label: string
  time_label?: string
  actor?: string
  work?: string
  route_type?: GeoDimension | string
  interpretation?: string
  evidences?: GeoEvidenceItem[]
}

export interface GeoMapData {
  title: string
  summary?: string
  timeline_span?: string
  key_figures?: string[]
  points: GeoMapPoint[]
  routes: GeoMapRoute[]
}

export interface RagAttachment {
  id: string
  filename: string
  kind: 'image' | 'document' | string
  mime_type?: string
  url: string
  extracted_text?: string
  translated_text?: string
  preview_text?: string
  char_count?: number
  language_name?: string
}

export interface RagSession {
  id: string
  title: string
  scope_mode: string
  document_ids: string[]
  message_count: number
  preview: string
  created_at: string
  updated_at: string
}

export interface RagTrace {
  corpus_docs?: number
  corpus_blocks?: number
  candidate_hits?: number
  qualified_hits?: number
  selected_count?: number
  unique_docs_hit?: number
  top_similarity?: number
  retrieval_ms?: number
  base_terms?: string[]
  cross_lingual_terms?: Record<string, string[]>
  agent_intent?: string
  agent_steps?: AgentStep[]
  images?: RagRetrievedImage[]
  knowledge_graph?: KnowledgeGraphData
  geo_map?: GeoMapData
  memory_used_turns?: number
  needs_kg?: boolean
  kg_reason?: string
  needs_map?: boolean
  map_reason?: string
  settings?: Partial<RagSettings>
}

export interface GlobalRagMessage {
  id: string
  session_id?: string
  role: 'user' | 'assistant'
  content: string
  scope_mode: 'all' | 'selected' | 'current' | string
  document_ids: string[]
  citations: RagCitation[]
  rag_trace?: RagTrace
  attachments?: RagAttachment[]
  model_label: string
  created_at: string
}

export interface VramReleaseResult {
  released: boolean
  pipelines_freed: number
  vllm_slept: boolean
  ollama_unloaded: boolean
  message: string
}

export interface GpuProcessInfo {
  scope: string
  component: string
  container: string
  model: string
  pid: number
  process_name: string
  memory_mb: number
  status: string
  releasable: boolean
}

export interface VramOverview {
  gpu_name: string
  gpu_used_mb: number
  gpu_total_mb: number
  gpu_free_mb: number
  gpu_util_pct: number
  project_used_mb: number
  vllm_running: boolean
  processes: GpuProcessInfo[]
}

export interface AuthUser {
  id: string
  username: string
  role: 'admin' | 'user' | string
  display_name: string
  is_active: boolean
  doc_count?: number
  created_at?: string
}

export interface AuthStatus {
  auth_required: boolean
  authenticated: boolean
  user?: AuthUser | null
}

export interface TunnelStatus {
  running: boolean
  mode: 'quick' | 'named' | string
  has_token: boolean
  custom_domain: string
  quick_url: string
  public_url: string
}

export interface SystemLogEntry {
  seq: number
  timestamp: string
  level: string
  logger: string
  message: string
}

export interface TaskLogRecord {
  id: string
  filename: string
  status: string
  stage: string
  page_count: number
  processed_pages: number
  translation_status: string
  error_message: string
  updated_at: string
}

export interface SystemLogsResponse {
  entries: SystemLogEntry[]
  total_buffered: number
  task_records: TaskLogRecord[]
}

export const BLOCK_LABEL_ZH: Record<string, string> = {
  doc_title: '主标题',
  section_title: '章节标题',
  text: '正文',
  table: '表格',
  formula: '公式',
  figure: '图像',
  chart: '图表',
  seal: '印章',
  header: '页眉',
  footer: '页脚',
  footnote: '脚注',
  caption: '图题',
}

export const QUALITY_ZH: Record<string, string> = {
  photo: '拍摄图',
  scan: '扫描件',
  electronic: '电子版',
  unknown: '待检测',
}

export const STATUS_ZH: Record<string, string> = {
  queued: '排队中',
  processing: '识别中',
  paused: '已暂停',
  completed: '已完成',
  failed: '失败',
}

export type LiaozhaiDocType =
  | 'chinese_original'
  | 'foreign_translation'
  | 'foreign_adaptation'
  | 'chinese_retranslation'

export interface LiaozhaiMapRecord {
  id: string
  norm_work: string
  raw_story: string
  story_canonical: string
  year: number | null
  year_raw: string
  translator: string
  translator_list: string[]
  translator_nationality: string[]
  doc_type: LiaozhaiDocType
  doc_type_label: string
  has_reference: string
  genre: string
  genre_raw?: string
  carrier: string
  carrier_raw?: string
  work_title: string
  pub_id: string
  language: string
  raw_country: string
  country_norm: string
  country_lat: number
  country_lng: number
  raw_city: string
  city_norm: string
  city_lat: number
  city_lng: number
  place_inferred?: boolean
  publisher: string
  edition: string
}

export interface LiaozhaiMapSummary {
  total_records: number
  unique_publications: number
  unique_stories: number
  country_count: number
  city_count: number
  min_year: number
  max_year: number
  unlocated_count: number
  by_doc_type: Record<LiaozhaiDocType, number>
}

export interface LiaozhaiMapDataset {
  source_filename: string
  is_custom: boolean
  updated_at: string
  summary: LiaozhaiMapSummary
  records: LiaozhaiMapRecord[]
}
