import type {
  BatchItem,
  BlockItem,
  DocumentDetail,
  DocumentSummary,
  ExportFormat,
  ExportLayout,
  PreprocessMode,
  SystemStatus,
} from '@/types/ocr'

const API_BASE = '/api'

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${url}`, init)
  if (!resp.ok) {
    let msg = `请求失败 (${resp.status})`
    try {
      const data = await resp.json()
      if (data?.detail) msg = String(data.detail)
    } catch {
      // ignore parse failure
    }
    throw new Error(msg)
  }
  return resp.json() as Promise<T>
}

export const ocrApi = {
  getSystemHealth(): Promise<SystemStatus> {
    return request<SystemStatus>('/system/health')
  },

  listDocuments(params?: {
    status?: string
    language?: string
    category?: string
    query?: string
  }): Promise<DocumentSummary[]> {
    const qs = new URLSearchParams()
    if (params?.status) qs.set('status', params.status)
    if (params?.language) qs.set('language', params.language)
    if (params?.category) qs.set('category', params.category)
    if (params?.query) qs.set('query', params.query)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request<DocumentSummary[]>(`/documents${suffix}`)
  },

  getDocument(docId: string): Promise<DocumentDetail> {
    return request<DocumentDetail>(`/documents/${docId}`)
  },

  async uploadDocuments(
    files: File[],
    preprocessMode: PreprocessMode,
    category: string,
    batchName?: string
  ): Promise<BatchItem> {
    const form = new FormData()
    for (const f of files) {
      form.append('files', f)
    }
    form.append('preprocess_mode', preprocessMode)
    form.append('category', category)
    if (batchName) {
      form.append('batch_name', batchName)
    }
    return request<BatchItem>('/documents/upload', {
      method: 'POST',
      body: form,
    })
  },

  updateBlock(docId: string, blockId: string, editedContent: string): Promise<BlockItem> {
    return request<BlockItem>(`/documents/${docId}/blocks/${blockId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ edited_content: editedContent }),
    })
  },

  updateDocumentMeta(
    docId: string,
    payload: { category?: string; preprocess_mode?: PreprocessMode }
  ): Promise<DocumentSummary> {
    return request<DocumentSummary>(`/documents/${docId}/meta`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
  },

  reprocessDocument(docId: string, preprocessMode?: PreprocessMode): Promise<DocumentSummary> {
    const qs = preprocessMode ? `?preprocess_mode=${encodeURIComponent(preprocessMode)}` : ''
    return request<DocumentSummary>(`/documents/${docId}/reprocess${qs}`, {
      method: 'POST',
    })
  },

  deleteDocument(docId: string): Promise<{ deleted: string }> {
    return request<{ deleted: string }>(`/documents/${docId}`, {
      method: 'DELETE',
    })
  },

  listBatches(): Promise<BatchItem[]> {
    return request<BatchItem[]>('/batches')
  },

  getDocumentExportUrl(
    docId: string,
    format: ExportFormat,
    layout: ExportLayout,
    includeLanguageTags: boolean,
    includeOriginalImages: boolean
  ): string {
    const qs = new URLSearchParams({
      format,
      layout,
      include_language_tags: String(includeLanguageTags),
      include_original_images: String(includeOriginalImages),
    })
    return `${API_BASE}/exports/document/${docId}?${qs.toString()}`
  },

  async exportBatchZip(payload: {
    document_ids: string[]
    format: ExportFormat
    layout: ExportLayout
    include_language_tags: boolean
    include_original_images: boolean
  }): Promise<Blob> {
    const resp = await fetch(`${API_BASE}/exports/batch`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    if (!resp.ok) {
      throw new Error(`批量导出失败 (${resp.status})`)
    }
    return resp.blob()
  },

  subscribeEvents(onEvent: (data: any) => void): EventSource {
    const es = new EventSource(`${API_BASE}/documents/events`)
    es.onmessage = (ev) => {
      try {
        const parsed = JSON.parse(ev.data)
        onEvent(parsed)
      } catch {
        // ignore keep-alive
      }
    }
    return es
  },
}
