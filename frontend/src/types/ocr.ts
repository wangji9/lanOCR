export type PreprocessMode = 'auto' | 'photo' | 'scan' | 'electronic' | 'none'
export type ExportFormat = 'docx' | 'pdf' | 'html' | 'md' | 'txt' | 'json'
export type ExportLayout = 'original' | 'reading'
export type ResultViewMode = 'original' | 'reading' | 'edit'
export type SerifPreset = 'classic' | 'editorial' | 'multilingual'
export type PaperTheme = 'ivory' | 'parchment' | 'white' | 'ink'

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
  language_code: string
  language_name: string
  language_native: string
  confidence: number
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
  preprocess_mode: string
  detected_quality: string
  status: 'queued' | 'processing' | 'completed' | 'failed' | string
  stage: string
  progress: number
  page_count: number
  processed_pages: number
  primary_language: string
  languages: LanguageTag[]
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
}

export interface SystemStatus {
  status: string
  model_name: string
  pipeline_version: string
  vllm_connected: boolean
  vllm_models: string[]
  preprocess_processes: number
  ocr_workers: number
  vl_rec_max_concurrency: number
  active_jobs: number
  total_documents: number
}

export interface TypographyConfig {
  serifPreset: SerifPreset
  fontSizePt: number
  lineHeight: number
  letterSpacing: 'normal' | 'wide'
  paperTheme: PaperTheme
  showLanguageTags: boolean
  showBlockBorders: boolean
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

export const BLOCK_LABEL_COLOR: Record<string, string> = {
  doc_title: '#1e3a5f',
  section_title: '#2b547e',
  text: '#166534',
  table: '#92400e',
  formula: '#6b21a8',
  figure: '#0f766e',
  chart: '#0f766e',
  seal: '#9a3412',
  header: '#57534e',
  footer: '#57534e',
  footnote: '#57534e',
  caption: '#4338ca',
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
  completed: '已完成',
  failed: '失败',
}
