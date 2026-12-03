import type {
  BatchItem,
  BlockItem,
  ChatMessage,
  DocumentDetail,
  DocumentSearchHit,
  DocumentSummary,
  ExportFormat,
  ExportLayout,
  PreprocessMode,
  SearchHit,
  SummaryItem,
  SummaryScope,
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
      // ignore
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
    country?: string
    category?: string
    query?: string
    date_from?: string
    date_to?: string
  }): Promise<DocumentSummary[]> {
    const qs = new URLSearchParams()
    if (params?.status) qs.set('status', params.status)
    if (params?.language) qs.set('language', params.language)
    if (params?.country) qs.set('country', params.country)
    if (params?.category) qs.set('category', params.category)
    if (params?.query) qs.set('query', params.query)
    if (params?.date_from) qs.set('date_from', params.date_from)
    if (params?.date_to) qs.set('date_to', params.date_to)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request<DocumentSummary[]>(`/documents${suffix}`)
  },

  searchLibrary(params: {
    q: string
    language?: string
    country?: string
    date_from?: string
    date_to?: string
  }): Promise<SearchHit[]> {
    const qs = new URLSearchParams({ q: params.q })
    if (params.language) qs.set('language', params.language)
    if (params.country) qs.set('country', params.country)
    if (params.date_from) qs.set('date_from', params.date_from)
    if (params.date_to) qs.set('date_to', params.date_to)
    return request<SearchHit[]>(`/documents/search?${qs.toString()}`)
  },

  searchDocument(docId: string, q: string): Promise<DocumentSearchHit[]> {
    return request<DocumentSearchHit[]>(`/documents/${docId}/search?q=${encodeURIComponent(q)}`)
  },

  getDocument(docId: string): Promise<DocumentDetail> {
    return request<DocumentDetail>(`/documents/${docId}`)
  },

  async uploadDocuments(
    files: File[],
    preprocessMode: PreprocessMode,
    category: string,
    country = ''
  ): Promise<BatchItem> {
    const form = new FormData()
    for (const f of files) {
      form.append('files', f)
    }
    form.append('preprocess_mode', preprocessMode)
    form.append('category', category)
    if (country) form.append('country', country)
    return request<BatchItem>('/documents/upload', {
      method: 'POST',
      body: form,
    })
  },

  updateBlock(
    docId: string,
    blockId: string,
    payload: { edited_content?: string; translated_content?: string }
  ): Promise<BlockItem> {
    return request<BlockItem>(`/documents/${docId}/blocks/${blockId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
  },

  updateDocumentMeta(
    docId: string,
    payload: { category?: string; country?: string; preprocess_mode?: PreprocessMode }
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

  translateDocument(docId: string, force = false): Promise<DocumentSummary> {
    return request<DocumentSummary>(`/documents/${docId}/translate?force=${force}`, {
      method: 'POST',
    })
  },

  getSummaries(docId: string, scope?: SummaryScope): Promise<SummaryItem[]> {
    const qs = scope ? `?scope=${scope}` : ''
    return request<SummaryItem[]>(`/documents/${docId}/summaries${qs}`)
  },

  generateSummaries(docId: string, scope: SummaryScope, force = false): Promise<SummaryItem[]> {
    return request<SummaryItem[]>(`/documents/${docId}/summaries`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ scope, force }),
    })
  },

  getChatHistory(docId: string): Promise<ChatMessage[]> {
    return request<ChatMessage[]>(`/documents/${docId}/chat`)
  },

  sendChat(docId: string, question: string): Promise<ChatMessage> {
    return request<ChatMessage>(`/documents/${docId}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question }),
    })
  },

  async streamChat(
    docId: string,
    question: string,
    handlers: {
      onCitations?: (citations: ChatMessage['citations']) => void
      onDelta?: (delta: string) => void
      onDone?: (msg: ChatMessage) => void
      onError?: (message: string) => void
    }
  ): Promise<void> {
    const resp = await fetch(`${API_BASE}/documents/${docId}/chat/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question }),
    })
    if (!resp.ok || !resp.body) {
      let msg = `对话请求失败 (${resp.status})`
      try {
        const data = await resp.json()
        if (data?.detail) msg = String(data.detail)
      } catch {
        // ignore
      }
      throw new Error(msg)
    }

    const reader = resp.body.getReader()
    const decoder = new TextDecoder('utf-8')
    let buffer = ''

    const processLine = (line: string) => {
      const trimmed = line.trim()
      if (!trimmed.startsWith('data:')) return
      const jsonStr = trimmed.slice(5).trim()
      if (!jsonStr) return
      try {
        const ev = JSON.parse(jsonStr)
        if (ev.type === 'citations' && ev.citations) {
          handlers.onCitations?.(ev.citations)
        } else if (ev.type === 'delta' && ev.content) {
          handlers.onDelta?.(String(ev.content))
        } else if (ev.type === 'done' && ev.message) {
          handlers.onDone?.(ev.message as ChatMessage)
        } else if (ev.type === 'error') {
          handlers.onError?.(String(ev.message || '对话失败'))
        }
      } catch {
        // ignore malformed chunk
      }
    }

    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''
      for (const ln of lines) {
        processLine(ln)
      }
    }
    if (buffer.trim()) {
      processLine(buffer)
    }
  },

  clearChat(docId: string): Promise<{ cleared: string }> {
    return request<{ cleared: string }>(`/documents/${docId}/chat`, {
      method: 'DELETE',
    })
  },

  deleteDocument(docId: string): Promise<{ deleted: string }> {
    return request<{ deleted: string }>(`/documents/${docId}`, {
      method: 'DELETE',
    })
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
