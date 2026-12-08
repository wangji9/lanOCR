import type {
  AIProfile,
  AIProfileTestResult,
  BatchItem,
  BlockItem,
  ChatMessage,
  DocumentDetail,
  DocumentSearchHit,
  DocumentSummary,
  ExportFormat,
  ExportLayout,
  ExportSection,
  GlobalRagMessage,
  PreprocessMode,
  SearchHit,
  SummaryItem,
  SummaryScope,
  SystemLogsResponse,
  SystemStatus,
  VramReleaseResult,
} from '@/types/ocr'

const API_BASE = '/api'
let onUnauthorizedCb: (() => void) | null = null

export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorizedCb = fn
}

async function consumeSseStream<TMessage>(
  url: string,
  payload: Record<string, unknown>,
  handlers: {
    onSession?: (session: import('@/types/ocr').RagSession) => void
    onAgentStep?: (step: import('@/types/ocr').AgentStep) => void
    onTrace?: (trace: import('@/types/ocr').RagTrace) => void
    onCitations?: (citations: any[]) => void
    onDelta?: (delta: string) => void
    onDone?: (msg: TMessage) => void
    onError?: (message: string) => void
  }
): Promise<void> {
  const resp = await fetch(`${API_BASE}${url}`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (resp.status === 401) {
    onUnauthorizedCb?.()
  }
  if (!resp.ok || !resp.body) {
    let msg = `请求失败 (${resp.status})`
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
      if (ev.type === 'session' && ev.session) {
        handlers.onSession?.(ev.session)
      } else if (ev.type === 'agent_step' && ev.step) {
        handlers.onAgentStep?.(ev.step)
      } else if (ev.type === 'rag_trace' && ev.trace) {
        handlers.onTrace?.(ev.trace)
      } else if (ev.type === 'citations' && ev.citations) {
        handlers.onCitations?.(ev.citations)
      } else if (ev.type === 'delta' && ev.content) {
        handlers.onDelta?.(String(ev.content))
      } else if (ev.type === 'done' && ev.message) {
        handlers.onDone?.(ev.message as TMessage)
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
    for (const ln of lines) processLine(ln)
  }
  if (buffer.trim()) processLine(buffer)
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${url}`, { credentials: 'same-origin', ...init })
  if (resp.status === 401 && !url.startsWith('/auth/login')) {
    onUnauthorizedCb?.()
  }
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
  getAuthStatus(): Promise<import('@/types/ocr').AuthStatus> {
    return request<import('@/types/ocr').AuthStatus>('/auth/status')
  },

  login(username: string, password: string): Promise<import('@/types/ocr').AuthStatus> {
    return request<import('@/types/ocr').AuthStatus>('/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    })
  },

  getCaptcha(): Promise<{ captcha_id: string; image_data_url: string; expires_in: number }> {
    return request<{ captcha_id: string; image_data_url: string; expires_in: number }>('/auth/captcha')
  },

  register(
    username: string,
    password: string,
    displayName = '',
    captchaId = '',
    captchaCode = '',
    agreedTerms = false
  ): Promise<import('@/types/ocr').AuthStatus> {
    return request<import('@/types/ocr').AuthStatus>('/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        username,
        password,
        display_name: displayName,
        captcha_id: captchaId,
        captcha_code: captchaCode,
        agreed_terms: agreedTerms,
      }),
    })
  },

  listUsers(): Promise<import('@/types/ocr').AuthUser[]> {
    return request<import('@/types/ocr').AuthUser[]>('/auth/users')
  },

  setUserActive(userId: string, isActive: boolean): Promise<import('@/types/ocr').AuthUser> {
    return request<import('@/types/ocr').AuthUser>(`/auth/users/${userId}/active`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ is_active: isActive }),
    })
  },

  logout(): Promise<import('@/types/ocr').AuthStatus> {
    return request<import('@/types/ocr').AuthStatus>('/auth/logout', { method: 'POST' })
  },

  changePassword(currentPassword: string, newPassword: string): Promise<{ updated: boolean }> {
    return request<{ updated: boolean }>('/auth/change-password', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    })
  },

  getTunnelStatus(): Promise<import('@/types/ocr').TunnelStatus> {
    return request<import('@/types/ocr').TunnelStatus>('/system/tunnel')
  },

  updateTunnel(payload: { cf_tunnel_token?: string; custom_domain?: string }): Promise<import('@/types/ocr').TunnelStatus> {
    return request<import('@/types/ocr').TunnelStatus>('/system/tunnel', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
  },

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
      const rel = (f as File & { webkitRelativePath?: string }).webkitRelativePath || f.name
      form.append('files', f, rel)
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
    payload: {
      filename?: string
      category?: string
      country?: string
      notes?: string
      preprocess_mode?: PreprocessMode
    }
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

  pauseDocument(docId: string): Promise<DocumentSummary> {
    return request<DocumentSummary>(`/documents/${docId}/pause`, {
      method: 'POST',
    })
  },

  resumeDocument(docId: string, forceReocr = false): Promise<DocumentSummary> {
    return request<DocumentSummary>(`/documents/${docId}/resume?force_reocr=${forceReocr}`, {
      method: 'POST',
    })
  },

  pauseAllTasks(): Promise<{ paused: number }> {
    return request<{ paused: number }>('/documents/tasks/pause-all', {
      method: 'POST',
    })
  },

  resumeAllTasks(): Promise<{ resumed: number }> {
    return request<{ resumed: number }>('/documents/tasks/resume-all', {
      method: 'POST',
    })
  },

  deduplicateDocuments(): Promise<{ removed: number }> {
    return request<{ removed: number }>('/documents/deduplicate', {
      method: 'POST',
    })
  },

  translateDocument(docId: string, force = false): Promise<DocumentSummary> {
    return request<DocumentSummary>(`/documents/${docId}/translate?force=${force}&async_mode=true`, {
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

  streamChat(
    docId: string,
    question: string,
    handlers: {
      onCitations?: (citations: ChatMessage['citations']) => void
      onDelta?: (delta: string) => void
      onDone?: (msg: ChatMessage) => void
      onError?: (message: string) => void
    }
  ): Promise<void> {
    return consumeSseStream<ChatMessage>(`/documents/${docId}/chat/stream`, { question }, handlers)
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
    sections: ExportSection[],
    includeLanguageTags: boolean,
    includeOriginalImages: boolean
  ): string {
    const qs = new URLSearchParams({
      format,
      layout,
      sections: sections.join(','),
      include_language_tags: String(includeLanguageTags),
      include_original_images: String(includeOriginalImages),
    })
    return `${API_BASE}/exports/document/${docId}?${qs.toString()}`
  },

  async exportBatchZip(payload: {
    document_ids: string[]
    format: ExportFormat
    layout: ExportLayout
    sections: ExportSection[]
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

  listAiProfiles(): Promise<AIProfile[]> {
    return request<AIProfile[]>('/ai/profiles')
  },

  createAiProfile(payload: {
    name: string
    provider_type?: string
    base_url: string
    api_key: string
    model_name: string
    description?: string
  }): Promise<AIProfile> {
    return request<AIProfile>('/ai/profiles', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
  },

  updateAiProfile(
    profileId: string,
    payload: {
      name: string
      provider_type?: string
      base_url: string
      api_key: string
      model_name: string
      description?: string
    }
  ): Promise<AIProfile> {
    return request<AIProfile>(`/ai/profiles/${profileId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
  },

  deleteAiProfile(profileId: string): Promise<{ deleted: boolean }> {
    return request<{ deleted: boolean }>(`/ai/profiles/${profileId}`, {
      method: 'DELETE',
    })
  },

  activateAiProfile(profileId: string): Promise<{ active_ai_profile_id: string; active_ai_label: string }> {
    return request(`/ai/profiles/${profileId}/activate`, { method: 'POST' })
  },

  testAiProfileRaw(payload: {
    base_url: string
    api_key: string
    model_name: string
  }): Promise<AIProfileTestResult> {
    return request<AIProfileTestResult>('/ai/profiles/test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
  },

  testAiProfileSaved(profileId: string): Promise<AIProfileTestResult> {
    return request<AIProfileTestResult>(`/ai/profiles/${profileId}/test`, { method: 'POST' })
  },

  getRagSettings(): Promise<import('@/types/ocr').RagSettings> {
    return request<import('@/types/ocr').RagSettings>('/ai/rag/settings')
  },

  updateRagSettings(payload: import('@/types/ocr').RagSettings): Promise<import('@/types/ocr').RagSettings> {
    return request<import('@/types/ocr').RagSettings>('/ai/rag/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
  },

  getRagSessions(): Promise<import('@/types/ocr').RagSession[]> {
    return request<import('@/types/ocr').RagSession[]>('/ai/rag/sessions')
  },

  createRagSession(payload?: {
    title?: string
    scope_mode?: 'all' | 'selected' | 'current'
    document_ids?: string[]
  }): Promise<import('@/types/ocr').RagSession> {
    return request<import('@/types/ocr').RagSession>('/ai/rag/sessions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload || {}),
    })
  },

  renameRagSession(sessionId: string, title: string): Promise<import('@/types/ocr').RagSession> {
    return request<import('@/types/ocr').RagSession>(`/ai/rag/sessions/${sessionId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title }),
    })
  },

  deleteRagSession(sessionId: string): Promise<{ deleted: boolean }> {
    return request<{ deleted: boolean }>(`/ai/rag/sessions/${sessionId}`, { method: 'DELETE' })
  },

  async uploadRagAttachments(files: File[]): Promise<import('@/types/ocr').RagAttachment[]> {
    const fd = new FormData()
    for (const f of files) fd.append('files', f)
    return request<import('@/types/ocr').RagAttachment[]>('/ai/rag/attachments', {
      method: 'POST',
      body: fd,
    })
  },

  getRagHistory(sessionId?: string): Promise<GlobalRagMessage[]> {
    const qs = sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : ''
    return request<GlobalRagMessage[]>(`/ai/rag/history${qs}`)
  },

  clearRagHistory(sessionId?: string): Promise<{ cleared: boolean }> {
    const qs = sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : ''
    return request<{ cleared: boolean }>(`/ai/rag/history${qs}`, { method: 'DELETE' })
  },

  streamGlobalRag(
    payload: {
      question: string
      session_id?: string
      scope_mode: 'all' | 'selected' | 'current'
      document_ids: string[]
      attachments?: import('@/types/ocr').RagAttachment[]
      rag_settings?: import('@/types/ocr').RagSettings
    },
    handlers: {
      onSession?: (session: import('@/types/ocr').RagSession) => void
      onAgentStep?: (step: import('@/types/ocr').AgentStep) => void
      onTrace?: (trace: import('@/types/ocr').RagTrace) => void
      onCitations?: (citations: GlobalRagMessage['citations']) => void
      onDelta?: (delta: string) => void
      onDone?: (msg: GlobalRagMessage) => void
      onError?: (message: string) => void
    }
  ): Promise<void> {
    return consumeSseStream<GlobalRagMessage>('/ai/rag/chat/stream', payload, handlers)
  },

  updateSystemPreferences(payload: {
    active_ai_profile_id?: string
    auto_release_vram?: boolean
    vram_idle_seconds?: number
  }): Promise<SystemStatus> {
    return request<SystemStatus>('/system/preferences', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
  },

  getDocumentGeoMap(docId: string, force = false): Promise<{ document_id: string; geo_map: import('@/types/ocr').GeoMapData }> {
    const method = force ? 'POST' : 'GET'
    return request<{ document_id: string; geo_map: import('@/types/ocr').GeoMapData }>(
      `/ai/documents/${docId}/geo-map?force=${force}`,
      { method }
    )
  },

  getLibraryGeoAtlas(force = false): Promise<{ geo_map: import('@/types/ocr').GeoMapData }> {
    const method = force ? 'POST' : 'GET'
    return request<{ geo_map: import('@/types/ocr').GeoMapData }>(`/ai/library/geo-atlas?force=${force}`, {
      method,
    })
  },

  getLibraryOntology(forceExpand = false): Promise<{ ontology: import('@/types/ocr').LibraryOntology }> {
    return request<{ ontology: import('@/types/ocr').LibraryOntology }>(`/ai/library/ontology?force_expand=${forceExpand}`)
  },

  expandLibraryOntology(): Promise<{ ontology: import('@/types/ocr').LibraryOntology }> {
    return request<{ ontology: import('@/types/ocr').LibraryOntology }>('/ai/library/ontology/expand', {
      method: 'POST',
    })
  },

  saveLibraryOntology(
    payload: import('@/types/ocr').LibraryOntology
  ): Promise<{ ontology: import('@/types/ocr').LibraryOntology }> {
    return request<{ ontology: import('@/types/ocr').LibraryOntology }>('/ai/library/ontology', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
  },

  getLibraryKg(): Promise<{ knowledge_graph: import('@/types/ocr').KnowledgeGraphData }> {
    return request<{ knowledge_graph: import('@/types/ocr').KnowledgeGraphData }>('/ai/library/kg')
  },

  syncLibraryKg(
    mode: 'incremental' | 'rebuild' = 'incremental',
    evolveOntology = true,
    maxDocs = 24
  ): Promise<{
    knowledge_graph: import('@/types/ocr').KnowledgeGraphData
    ontology: import('@/types/ocr').LibraryOntology
  }> {
    return request('/ai/library/kg/sync', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode, evolve_ontology: evolveOntology, max_docs: maxDocs }),
    })
  },

  async syncLibraryKgStream(
    payload: { mode: 'incremental' | 'rebuild'; evolve_ontology: boolean; max_docs: number },
    handlers: {
      onProgress?: (p: { processed: number; total: number; pct: number; current_doc: string }) => void
      onDone?: (res: {
        knowledge_graph: import('@/types/ocr').KnowledgeGraphData
        ontology: import('@/types/ocr').LibraryOntology
      }) => void
      onError?: (msg: string) => void
    }
  ): Promise<void> {
    const resp = await fetch(`${API_BASE}/ai/library/kg/sync/stream`, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    if (resp.status === 401) onUnauthorizedCb?.()
    if (!resp.ok || !resp.body) {
      throw new Error(`同步请求失败 (${resp.status})`)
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
        if (ev.type === 'progress') handlers.onProgress?.(ev)
        else if (ev.type === 'done') handlers.onDone?.(ev)
        else if (ev.type === 'error') handlers.onError?.(String(ev.message || '图谱同步失败'))
      } catch {
        // ignore partial chunk
      }
    }
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''
      for (const ln of lines) processLine(ln)
    }
    if (buffer.trim()) processLine(buffer)
  },

  getDocumentKg(
    docId: string,
    force = false,
    evolveOntology = true
  ): Promise<{ document_id: string; knowledge_graph: import('@/types/ocr').KnowledgeGraphData }> {
    const method = force ? 'POST' : 'GET'
    return request(`/ai/documents/${docId}/kg?force=${force}&evolve_ontology=${evolveOntology}`, { method })
  },

  getLiaozhaiDataset(): Promise<{ dataset: import('@/types/ocr').LiaozhaiMapDataset }> {
    return request('/ai/library/liaozhai-map')
  },

  uploadLiaozhaiDataset(
    file: File,
    mode: 'replace' | 'append' = 'replace'
  ): Promise<{ dataset: import('@/types/ocr').LiaozhaiMapDataset }> {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('mode', mode)
    return request('/ai/library/liaozhai-map/upload', {
      method: 'POST',
      body: fd,
    })
  },

  resetLiaozhaiDataset(): Promise<{ dataset: import('@/types/ocr').LiaozhaiMapDataset }> {
    return request('/ai/library/liaozhai-map/reset', { method: 'POST' })
  },

  getVramStatus(): Promise<import('@/types/ocr').VramOverview> {
    return request<import('@/types/ocr').VramOverview>('/system/vram')
  },

  releaseVram(scope: 'all' | 'vllm' | 'layout' | 'ollama' = 'all'): Promise<VramReleaseResult> {
    return request<VramReleaseResult>(`/system/release-vram?scope=${scope}`, { method: 'POST' })
  },

  wakeVllm(): Promise<SystemStatus> {
    return request<SystemStatus>('/system/wake-vllm', { method: 'POST' })
  },

  getSystemLogs(params?: { limit?: number; level?: string; q?: string }): Promise<SystemLogsResponse> {
    const qs = new URLSearchParams()
    if (params?.limit) qs.set('limit', String(params.limit))
    if (params?.level) qs.set('level', params.level)
    if (params?.q) qs.set('q', params.q)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request<SystemLogsResponse>(`/system/logs${suffix}`)
  },

  clearSystemLogs(): Promise<{ cleared: number }> {
    return request<{ cleared: number }>('/system/logs', { method: 'DELETE' })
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
