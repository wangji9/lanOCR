import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { ocrApi, setUnauthorizedHandler } from '@/api/client'
import type {
  AIProfile,
  AIProfileTestResult,
  AuthUser,
  BlockItem,
  ChatMessage,
  DocumentDetail,
  DocumentSearchHit,
  DocumentSummary,
  GeoMapData,
  GlobalRagMessage,
  KnowledgeGraphData,
  LibraryOntology,
  PreprocessMode,
  RagAttachment,
  RagSession,
  RagSettings,
  SearchHit,
  SummaryItem,
  SummaryScope,
  SystemStatus,
  VramReleaseResult,
} from '@/types/ocr'

export interface ReaderSettings {
  fontPreset: 'serif' | 'sans' | 'kai'
  fontSizePt: number
  lineHeight: number
  paperTheme: 'white' | 'ivory' | 'slate'
  showLanguageTags: boolean
  showInlineTranslation: boolean
}

export type WorkspaceTab = 'doc' | 'translate' | 'json' | 'edit' | 'summary' | 'map' | 'kg' | 'chat'

export const useOcrStore = defineStore('ocr', () => {
  const authReady = ref(false)
  const authRequired = ref(true)
  const authenticated = ref(false)
  const currentUser = ref<AuthUser | null>(null)
  const isAdmin = computed(() => currentUser.value?.role === 'admin')
  const authLoading = ref(false)
  const authError = ref('')

  const systemStatus = ref<SystemStatus | null>(null)
  const documents = ref<DocumentSummary[]>([])
  const activeDocument = ref<DocumentDetail | null>(null)
  const activePageIndex = ref(0)

  // Hover / focus linkage & synchronized zoom / scroll across Source, OCR, and Translation panes
  const hoveredBlockId = ref<string | null>(null)
  const focusedBlockId = ref<string | null>(null)
  const workspaceZoom = ref(1)
  const scrollSyncState = ref<{ origin: string; ratio: number; seq: number }>({
    origin: '',
    ratio: 0,
    seq: 0,
  })

  // Layout state
  const view = ref<'home' | 'library' | 'workspace' | 'settings'>('home')
  const sidebarOpen = ref(typeof window !== 'undefined' ? window.innerWidth >= 1100 : true)
  const configDrawerOpen = ref(false)
  const mobilePane = ref<'source' | 'result' | 'translate'>('source')

  const imageKind = ref<'original' | 'preprocessed'>('original')
  const resultTab = ref<WorkspaceTab>('doc')
  const reader = ref<ReaderSettings>({
    fontPreset: 'sans',
    fontSizePt: 15,
    lineHeight: 1.8,
    paperTheme: 'white',
    showLanguageTags: false,
    showInlineTranslation: true,
  })

  const preprocessMode = ref<PreprocessMode>('auto')
  const uploading = ref(false)
  const uploadStatusText = ref('')
  const uploadSummaryText = ref('')
  const ignoredFiles = ref<Array<{ path: string; name: string; ext: string; reason: string }>>([])
  const errorMessage = ref('')
  const selectedIds = ref<string[]>([])

  // Sidebar & Library filters
  const sidebarSearch = ref('')
  const sidebarFilter = ref<'all' | 'processing' | 'translated' | 'figures'>('all')
  const libQuery = ref('')
  const libLanguage = ref('')
  const libCountry = ref('')
  const libCategory = ref('')
  const libDatePreset = ref<'all' | 'today' | '7d' | '30d' | 'custom'>('all')
  const libDateFrom = ref('')
  const libDateTo = ref('')
  const libSearchHits = ref<SearchHit[]>([])
  const libSearching = ref(false)

  // In-document search
  const docSearchQuery = ref('')
  const docSearchHits = ref<DocumentSearchHit[]>([])
  const docSearchCursor = ref(0)

  // AI Summary & Q&A state per active document
  const summaryScope = ref<SummaryScope>('document')
  const summariesByScope = ref<Record<SummaryScope, SummaryItem[]>>({
    document: [],
    page: [],
    section: [],
  })
  const summaryLoading = ref(false)
  const docGeoMap = ref<GeoMapData | null>(null)
  const docGeoLoading = ref(false)
  const libraryGeoAtlas = ref<GeoMapData | null>(null)
  const libraryAtlasLoading = ref(false)
  const liaozhaiDataset = ref<import('@/types/ocr').LiaozhaiMapDataset | null>(null)
  const liaozhaiLoading = ref(false)
  const liaozhaiUploading = ref(false)
  const docKgGraph = ref<KnowledgeGraphData | null>(null)
  const docKgLoading = ref(false)
  const libraryKgGraph = ref<KnowledgeGraphData | null>(null)
  const libraryKgLoading = ref(false)
  const libraryKgProgress = ref<{
    active: boolean
    processed: number
    total: number
    pct: number
    current_doc: string
  }>({
    active: false,
    processed: 0,
    total: 0,
    pct: 0,
    current_doc: '',
  })
  const libraryOntology = ref<LibraryOntology | null>(null)
  const ontologyLoading = ref(false)

  const chatMessages = ref<ChatMessage[]>([])
  const chatSending = ref(false)
  const streamingMsgId = ref<string | null>(null)

  // ccswitch API profiles & Global Floating RAG state
  const aiProfiles = ref<AIProfile[]>([])
  const ragOpen = ref(false)
  const ragScopeMode = ref<'all' | 'selected' | 'current'>('all')
  const ragSelectedDocIds = ref<string[]>([])
  const ragSessions = ref<RagSession[]>([])
  const activeRagSessionId = ref<string>('')
  const ragMessages = ref<GlobalRagMessage[]>([])
  const ragSending = ref(false)
  const streamingRagId = ref<string | null>(null)
  const ragSettings = ref<RagSettings>({
    top_k: 24,
    max_per_doc: 3,
    min_similarity: 0.08,
    max_tokens: 6144,
    temperature: 0.25,
    detail_level: 'comprehensive',
    cross_lingual_expand: true,
    include_bilingual_evidence: true,
    show_evidence_process: true,
    show_agent_thinking: true,
    agent_multi_round: true,
    enable_memory: true,
    memory_turns: 6,
    include_images: true,
    use_graph_rag: true,
    kg_mode: 'auto',
    map_mode: 'auto',
  })

  const exportOpen = ref(false)
  const exportTargetIds = ref<string[]>([])
  const exportPresetSections = ref<Array<'ocr' | 'translation' | 'summary' | 'chat'>>([
    'ocr',
    'translation',
    'summary',
    'chat',
  ])

  let eventSource: EventSource | null = null
  let healthTimer: number | null = null
  let errorTimer: number | null = null
  let lastPageTransSyncAt = 0

  const filteredSidebarDocs = computed(() => {
    const q = sidebarSearch.value.trim().toLowerCase()
    return documents.value.filter((d) => {
      if (sidebarFilter.value === 'processing' && d.status !== 'processing' && d.status !== 'queued') return false
      if (sidebarFilter.value === 'translated' && d.translation_status !== 'completed') return false
      if (sidebarFilter.value === 'figures' && !d.has_figures) return false
      if (q && !d.filename.toLowerCase().includes(q)) return false
      return true
    })
  })

  const availableCategories = computed(() => {
    const set = new Set<string>()
    for (const d of documents.value) {
      if (d.category) set.add(d.category)
    }
    return Array.from(set).sort()
  })

  const availableLanguages = computed(() => {
    const map = new Map<string, { code: string; name: string }>()
    for (const d of documents.value) {
      for (const l of d.languages) {
        if (!map.has(l.code)) map.set(l.code, { code: l.code, name: l.name })
      }
    }
    return Array.from(map.values())
  })

  const availableCountries = computed(() => {
    const set = new Set<string>()
    for (const d of documents.value) {
      if (d.country) set.add(d.country)
    }
    return Array.from(set).sort()
  })

  const resolvedDateRange = computed(() => {
    const today = new Date()
    const fmt = (dt: Date) => dt.toISOString().slice(0, 10)
    if (libDatePreset.value === 'today') {
      const t = fmt(today)
      return { from: t, to: t }
    }
    if (libDatePreset.value === '7d') {
      const start = new Date(today.getTime() - 6 * 86400000)
      return { from: fmt(start), to: fmt(today) }
    }
    if (libDatePreset.value === '30d') {
      const start = new Date(today.getTime() - 29 * 86400000)
      return { from: fmt(start), to: fmt(today) }
    }
    if (libDatePreset.value === 'custom') {
      return { from: libDateFrom.value, to: libDateTo.value }
    }
    return { from: '', to: '' }
  })

  const filteredLibraryDocs = computed(() => {
    const { from, to } = resolvedDateRange.value
    const q = libQuery.value.trim().toLowerCase()
    return documents.value.filter((d) => {
      if (
        libLanguage.value &&
        d.primary_language !== libLanguage.value &&
        !d.languages.some((l) => l.code === libLanguage.value)
      ) {
        return false
      }
      if (libCountry.value && d.country !== libCountry.value) return false
      if (libCategory.value && d.category !== libCategory.value) return false
      const day = (d.created_at || '').slice(0, 10)
      if (from && day < from) return false
      if (to && day > to) return false
      if (
        q &&
        !d.filename.toLowerCase().includes(q) &&
        !(d.country || '').toLowerCase().includes(q) &&
        !(d.notes || '').toLowerCase().includes(q)
      ) {
        return false
      }
      return true
    })
  })

  const currentPage = computed(() => {
    const doc = activeDocument.value
    if (!doc || !doc.pages.length) return null
    return doc.pages[Math.min(activePageIndex.value, doc.pages.length - 1)] || null
  })

  const activeProcessing = computed(
    () =>
      documents.value.filter(
        (d) => d.status === 'processing' || d.status === 'queued' || d.translation_status === 'translating'
      ).length
  )

  const resumableCount = computed(
    () =>
      documents.value.filter(
        (d) =>
          d.status === 'paused' ||
          d.status === 'failed' ||
          (d.status === 'completed' && (d.translation_status === 'paused' || d.translation_status === 'failed'))
      ).length
  )

  function showError(msg: string) {
    errorMessage.value = msg
    if (errorTimer) window.clearTimeout(errorTimer)
    errorTimer = window.setTimeout(() => (errorMessage.value = ''), 5000)
  }

  async function refreshHealth() {
    try {
      systemStatus.value = await ocrApi.getSystemHealth()
    } catch {
      systemStatus.value = null
    }
  }

  async function loadDocuments() {
    try {
      documents.value = await ocrApi.listDocuments()
    } catch (err: any) {
      showError(err?.message || '文档列表加载失败')
    }
  }

  async function runLibrarySearch() {
    const q = libQuery.value.trim()
    if (!q) {
      libSearchHits.value = []
      return
    }
    libSearching.value = true
    try {
      const { from, to } = resolvedDateRange.value
      libSearchHits.value = await ocrApi.searchLibrary({
        q,
        language: libLanguage.value || undefined,
        country: libCountry.value || undefined,
        date_from: from || undefined,
        date_to: to || undefined,
      })
    } catch (err: any) {
      showError(err?.message || '全文检索失败')
    } finally {
      libSearching.value = false
    }
  }

  async function runDocSearch() {
    const doc = activeDocument.value
    const q = docSearchQuery.value.trim()
    if (!doc || !q) {
      docSearchHits.value = []
      docSearchCursor.value = 0
      return
    }
    try {
      const hits = await ocrApi.searchDocument(doc.id, q)
      docSearchHits.value = hits
      docSearchCursor.value = 0
      if (hits.length) {
        jumpToSearchHit(hits[0])
      }
    } catch (err: any) {
      showError(err?.message || '文档内检索失败')
    }
  }

  function jumpToSearchHit(hit: { page_index: number; block_id: string }) {
    activePageIndex.value = hit.page_index
    if (hit.block_id) {
      focusedBlockId.value = hit.block_id
      window.setTimeout(() => {
        const el = document.getElementById(`result-block-${hit.block_id}`)
        el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
      }, 60)
    }
  }

  function stepDocSearch(delta: number) {
    const n = docSearchHits.value.length
    if (!n) return
    docSearchCursor.value = (docSearchCursor.value + delta + n) % n
    jumpToSearchHit(docSearchHits.value[docSearchCursor.value])
  }

  async function openDocument(docId: string, pageIndex = 0, blockId = '') {
    try {
      const detail = await ocrApi.getDocument(docId)
      activeDocument.value = detail
      activePageIndex.value = Math.min(pageIndex, Math.max(0, detail.pages.length - 1))
      hoveredBlockId.value = null
      focusedBlockId.value = blockId || null
      docSearchQuery.value = ''
      docSearchHits.value = []
      view.value = 'workspace'
      docGeoMap.value = null
      docKgGraph.value = null
      if (window.innerWidth < 1100) sidebarOpen.value = false
      loadDocumentExtras(docId)
      if (resultTab.value === 'map' && detail.status === 'completed') {
        void loadDocumentGeoMap(false)
      } else if (resultTab.value === 'kg' && detail.status === 'completed') {
        void loadDocumentKg(false)
      }
      if (blockId) {
        window.setTimeout(() => {
          document.getElementById(`result-block-${blockId}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
        }, 120)
      }
    } catch (err: any) {
      showError(err?.message || '文档加载失败')
    }
  }

  async function loadDocumentExtras(docId: string) {
    try {
      const [allSums, chats] = await Promise.all([
        ocrApi.getSummaries(docId),
        ocrApi.getChatHistory(docId),
      ])
      summariesByScope.value = {
        document: allSums.filter((s) => s.scope === 'document'),
        page: allSums.filter((s) => s.scope === 'page'),
        section: allSums.filter((s) => s.scope === 'section'),
      }
      chatMessages.value = chats
    } catch {
      // ignore if pending
    }
  }

  async function reloadActive() {
    if (!activeDocument.value) return
    const keepPage = activePageIndex.value
    const detail = await ocrApi.getDocument(activeDocument.value.id)
    activeDocument.value = detail
    activePageIndex.value = Math.min(keepPage, Math.max(0, detail.pages.length - 1))
  }

  function goHome() {
    view.value = 'home'
    activeDocument.value = null
    configDrawerOpen.value = false
    if (window.innerWidth < 1100) sidebarOpen.value = false
  }

  function openLibrary() {
    view.value = 'library'
    configDrawerOpen.value = false
    if (window.innerWidth < 1100) sidebarOpen.value = false
  }

  function openSettings() {
    if (!isAdmin.value) {
      showError('仅管理员可访问系统模型与显存设置')
      return
    }
    view.value = 'settings'
    configDrawerOpen.value = false
    if (window.innerWidth < 1100) sidebarOpen.value = false
  }

  async function uploadFiles(files: File[], country = '', category = '默认文档集') {
    if (!files.length) return
    uploading.value = true
    uploadSummaryText.value = ''
    try {
      // Chunk large folder uploads cleanly (max 8 files or 60MB per request)
      const chunks: File[][] = []
      let cur: File[] = []
      let curBytes = 0
      for (const f of files) {
        if (cur.length && (cur.length >= 8 || curBytes + f.size > 60 * 1024 * 1024)) {
          chunks.push(cur)
          cur = []
          curBytes = 0
        }
        cur.push(f)
        curBytes += f.size
      }
      if (cur.length) chunks.push(cur)

      let firstDocId = ''
      let totalCreated = 0
      let totalSkipped = 0
      let totalResumed = 0
      let failedChunks = 0

      for (let i = 0; i < chunks.length; i++) {
        const part = chunks[i]
        uploadStatusText.value = `正在上传第 ${i + 1}/${chunks.length} 批（共 ${files.length} 份）...`
        let batch = null
        let lastErr: any = null
        for (let attempt = 0; attempt < 2; attempt++) {
          try {
            batch = await ocrApi.uploadDocuments(part, preprocessMode.value, category || '默认文档集', country)
            lastErr = null
            break
          } catch (err: any) {
            lastErr = err
            await new Promise((r) => setTimeout(r, 600))
          }
        }
        if (lastErr || !batch) {
          failedChunks += 1
          continue
        }
        totalCreated += batch.created_docs ?? batch.documents?.length ?? 0
        totalSkipped += batch.skipped_existing_docs ?? 0
        totalResumed += batch.resumed_docs ?? 0
        if (!firstDocId && batch.documents?.length && (batch.created_docs ?? 1) > 0) {
          firstDocId = batch.documents[0].id
        }
      }

      await loadDocuments()
      const parts: string[] = []
      if (totalCreated > 0) parts.push(`新增解析 ${totalCreated} 份`)
      if (totalResumed > 0) parts.push(`断点续跑 ${totalResumed} 份`)
      if (totalSkipped > 0) parts.push(`跳过已识别 ${totalSkipped} 份`)
      if (failedChunks > 0) parts.push(`${failedChunks} 批上传异常`)
      uploadSummaryText.value = parts.length ? `导入完成：${parts.join(' · ')}` : ''
      if (failedChunks > 0) {
        showError(`部分批次上传失败（${failedChunks}/${chunks.length}），其余批次已正常导入`)
      }
      if (firstDocId && totalCreated <= 5) {
        await openDocument(firstDocId)
      }
    } catch (err: any) {
      showError(err?.message || '上传失败')
    } finally {
      uploading.value = false
      uploadStatusText.value = ''
    }
  }

  async function saveBlockEdit(
    blockId: string,
    payload: { edited_content?: string; translated_content?: string }
  ) {
    const doc = activeDocument.value
    if (!doc) return
    const updated = await ocrApi.updateBlock(doc.id, blockId, payload)
    for (const p of doc.pages) {
      const target = p.blocks.find((b: BlockItem) => b.id === blockId)
      if (target) {
        target.edited_content = updated.edited_content
        target.translated_content = updated.translated_content
      }
    }
  }

  async function triggerTranslate(force = false) {
    const doc = activeDocument.value
    if (!doc) return
    doc.translation_status = 'translating'
    try {
      await ocrApi.translateDocument(doc.id, force)
      await reloadActive()
    } catch (err: any) {
      doc.translation_status = 'failed'
      showError(err?.message || '翻译失败')
    }
  }

  async function generateSummaries(scope: SummaryScope, force = false) {
    const doc = activeDocument.value
    if (!doc) return
    summaryLoading.value = true
    try {
      const items = await ocrApi.generateSummaries(doc.id, scope, force)
      summariesByScope.value[scope] = items
    } catch (err: any) {
      showError(err?.message || 'AI 总结生成失败')
    } finally {
      summaryLoading.value = false
    }
  }

  async function sendChat(question: string) {
    const doc = activeDocument.value
    if (!doc || !question.trim()) return
    const q = question.trim()
    const userId = `temp-u-${Date.now()}`
    const botId = `stream-a-${Date.now()}`
    chatMessages.value.push(
      {
        id: userId,
        document_id: doc.id,
        role: 'user',
        content: q,
        citations: [],
        created_at: new Date().toISOString(),
      },
      {
        id: botId,
        document_id: doc.id,
        role: 'assistant',
        content: '',
        citations: [],
        created_at: new Date().toISOString(),
      }
    )
    chatSending.value = true
    streamingMsgId.value = botId

    const findBot = () => chatMessages.value.find((m) => m.id === botId)

    try {
      await ocrApi.streamChat(doc.id, q, {
        onCitations(cites) {
          const bot = findBot()
          if (bot) bot.citations = cites
        },
        onDelta(delta) {
          const bot = findBot()
          if (bot) bot.content += delta
        },
        onDone(saved) {
          const idx = chatMessages.value.findIndex((m) => m.id === botId)
          if (idx >= 0) chatMessages.value[idx] = saved
        },
        onError(msg) {
          const bot = findBot()
          if (bot && !bot.content) {
            bot.content = `⚠️ ${msg}`
          }
          showError(msg)
        },
      })
    } catch (err: any) {
      const bot = findBot()
      if (bot && !bot.content) {
        chatMessages.value = chatMessages.value.filter((m) => m.id !== botId)
      }
      showError(err?.message || '对话失败')
    } finally {
      chatSending.value = false
      streamingMsgId.value = null
    }
  }

  async function clearChat() {
    const doc = activeDocument.value
    if (!doc) return
    await ocrApi.clearChat(doc.id)
    chatMessages.value = []
  }

  async function reprocess(docId: string) {
    try {
      const updated = await ocrApi.reprocessDocument(docId)
      upsertDoc(updated)
      if (activeDocument.value?.id === docId) {
        activeDocument.value = { ...updated, pages: [] }
      }
    } catch (err: any) {
      showError(err?.message || '重新解析失败')
    }
  }

  async function pauseDocument(docId: string) {
    try {
      const updated = await ocrApi.pauseDocument(docId)
      upsertDoc(updated)
      if (activeDocument.value?.id === docId) {
        Object.assign(activeDocument.value, updated)
      }
    } catch (err: any) {
      showError(err?.message || '暂停失败')
    }
  }

  async function resumeDocument(docId: string, forceReocr = false) {
    try {
      const updated = await ocrApi.resumeDocument(docId, forceReocr)
      upsertDoc(updated)
      if (activeDocument.value?.id === docId) {
        Object.assign(activeDocument.value, updated)
      }
    } catch (err: any) {
      showError(err?.message || '继续任务失败')
    }
  }

  async function pauseAllTasks() {
    try {
      await ocrApi.pauseAllTasks()
      await loadDocuments()
    } catch (err: any) {
      showError(err?.message || '暂停全部任务失败')
    }
  }

  async function resumeAllTasks() {
    try {
      await ocrApi.resumeAllTasks()
      await loadDocuments()
    } catch (err: any) {
      showError(err?.message || '恢复任务失败')
    }
  }

  async function removeDocument(docId: string) {
    try {
      await ocrApi.deleteDocument(docId)
      documents.value = documents.value.filter((d) => d.id !== docId)
      selectedIds.value = selectedIds.value.filter((id) => id !== docId)
      if (activeDocument.value?.id === docId) goHome()
    } catch (err: any) {
      showError(err?.message || '删除失败')
    }
  }

  function upsertDoc(doc: DocumentSummary) {
    const idx = documents.value.findIndex((d) => d.id === doc.id)
    if (idx >= 0) documents.value[idx] = doc
    else documents.value.unshift(doc)
  }

  function toggleSelected(docId: string) {
    selectedIds.value = selectedIds.value.includes(docId)
      ? selectedIds.value.filter((id) => id !== docId)
      : [...selectedIds.value, docId]
  }

  function openExport(
    ids: string[],
    sections: Array<'ocr' | 'translation' | 'summary' | 'chat'> = ['ocr', 'translation', 'summary', 'chat']
  ) {
    if (!ids.length) return
    exportTargetIds.value = ids
    exportPresetSections.value = sections
    exportOpen.value = true
  }

  function focusBlock(id: string, originPane: 'source' | 'result' | 'translate' | 'search' = 'search') {
    focusedBlockId.value = id
    window.requestAnimationFrame(() => {
      if (originPane !== 'source') {
        document.getElementById(`source-box-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
      }
      if (originPane !== 'result') {
        document.getElementById(`result-block-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
      }
      if (originPane !== 'translate') {
        document.getElementById(`trans-block-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
      }
    })
  }

  function emitScrollSync(origin: string, ratio: number) {
    scrollSyncState.value = { origin, ratio, seq: scrollSyncState.value.seq + 1 }
  }

  function connectEvents() {
    if (eventSource) return
    if (authRequired.value && !authenticated.value) return
    eventSource = ocrApi.subscribeEvents((ev) => {
      if (ev?.type === 'tasks_paused' || ev?.type === 'tasks_resumed') {
        loadDocuments()
        return
      }
      if (!ev?.document) return
      upsertDoc(ev.document)
      const active = activeDocument.value
      if (active && active.id === ev.document.id) {
        if (ev.type === 'doc_completed' || ev.type === 'doc_failed' || ev.type === 'doc_translated') {
          reloadActive()
          loadDocumentExtras(active.id)
        } else if (ev.type === 'doc_page_translated') {
          Object.assign(active, ev.document)
          // Refresh pages periodically without flooding large 200-page payloads on every page event
          const now = Date.now()
          if ((ev.document.translated_pages ?? 0) <= 2 || now - lastPageTransSyncAt >= 2000) {
            lastPageTransSyncAt = now
            reloadActive()
          }
        } else if (ev.type === 'doc_summaries_ready') {
          loadDocumentExtras(active.id)
        } else {
          const prevPages = active.processed_pages ?? 0
          const nextPages = ev.document.processed_pages ?? 0
          Object.assign(active, ev.document)
          if (nextPages > prevPages || (nextPages > 0 && !(active.pages?.length))) {
            const now = Date.now()
            if (now - lastPageTransSyncAt >= 2000) {
              lastPageTransSyncAt = now
              reloadActive()
            }
          }
        }
      }
    })
    eventSource.onerror = () => {
      eventSource?.close()
      eventSource = null
      if (!authRequired.value || authenticated.value) {
        window.setTimeout(connectEvents, 3000)
      }
    }
  }

  function disconnectLive() {
    if (eventSource) {
      eventSource.close()
      eventSource = null
    }
    if (healthTimer) {
      window.clearInterval(healthTimer)
      healthTimer = null
    }
  }

  function resetUserScopedState() {
    documents.value = []
    activeDocument.value = null
    activePageIndex.value = 0
    selectedIds.value = []
    libSearchHits.value = []
    docSearchHits.value = []
    chatMessages.value = []
    summariesByScope.value = { document: [], page: [], section: [] }
    docGeoMap.value = null
    libraryGeoAtlas.value = null
    docKgGraph.value = null
    libraryKgGraph.value = null
    libraryOntology.value = null
    aiProfiles.value = []
    ragSessions.value = []
    activeRagSessionId.value = ''
    ragMessages.value = []
    ragSelectedDocIds.value = []
    ragOpen.value = false
    if (view.value === 'settings' || view.value === 'workspace') {
      view.value = 'home'
    }
  }

  async function bootstrapWorkspace() {
    const tasks: Array<Promise<unknown>> = [refreshHealth(), loadDocuments(), loadRagSessions(), loadRagSettings()]
    if (isAdmin.value) {
      tasks.push(loadAiProfiles())
    }
    await Promise.all(tasks)
    connectEvents()
    if (!healthTimer) healthTimer = window.setInterval(refreshHealth, 15000)
  }

  async function loadLibraryGeoAtlas(force = false) {
    libraryAtlasLoading.value = true
    try {
      const res = await ocrApi.getLibraryGeoAtlas(force)
      libraryGeoAtlas.value = res.geo_map
    } catch (err: any) {
      showError(err?.message || '全库时空传播地图生成失败')
    } finally {
      libraryAtlasLoading.value = false
    }
  }

  async function loadDocumentGeoMap(force = false) {
    const doc = activeDocument.value
    if (!doc) return
    docGeoLoading.value = true
    try {
      const res = await ocrApi.getDocumentGeoMap(doc.id, force)
      if (activeDocument.value?.id === doc.id) {
        docGeoMap.value = res.geo_map
      }
    } catch (err: any) {
      showError(err?.message || '地名地图解析失败')
    } finally {
      docGeoLoading.value = false
    }
  }

  async function loadLibraryOntology(forceExpand = false) {
    ontologyLoading.value = true
    try {
      const res = forceExpand ? await ocrApi.expandLibraryOntology() : await ocrApi.getLibraryOntology(false)
      libraryOntology.value = res.ontology
    } catch (err: any) {
      showError(err?.message || '领域本体加载或扩展失败')
    } finally {
      ontologyLoading.value = false
    }
  }

  async function saveLibraryOntology(payload: LibraryOntology) {
    ontologyLoading.value = true
    try {
      const res = await ocrApi.saveLibraryOntology(payload)
      libraryOntology.value = res.ontology
    } catch (err: any) {
      showError(err?.message || '保存领域本体失败')
    } finally {
      ontologyLoading.value = false
    }
  }

  async function loadLiaozhaiDataset(force = false) {
    if (liaozhaiDataset.value && !force) return
    liaozhaiLoading.value = true
    try {
      const res = await ocrApi.getLiaozhaiDataset()
      liaozhaiDataset.value = res.dataset
    } catch (err: any) {
      showError(err?.message || '加载《聊斋志异》传播数据集失败')
    } finally {
      liaozhaiLoading.value = false
    }
  }

  async function uploadLiaozhaiDataset(file: File, mode: 'replace' | 'append' = 'replace'): Promise<boolean> {
    liaozhaiUploading.value = true
    try {
      const res = await ocrApi.uploadLiaozhaiDataset(file, mode)
      liaozhaiDataset.value = res.dataset
      return true
    } catch (err: any) {
      showError(err?.message || '上传更新《聊斋》表格失败')
      return false
    } finally {
      liaozhaiUploading.value = false
    }
  }

  async function resetLiaozhaiDataset() {
    liaozhaiUploading.value = true
    try {
      const res = await ocrApi.resetLiaozhaiDataset()
      liaozhaiDataset.value = res.dataset
    } catch (err: any) {
      showError(err?.message || '恢复内置《聊斋》数据集失败')
    } finally {
      liaozhaiUploading.value = false
    }
  }

  async function loadLibraryKg() {
    libraryKgLoading.value = true
    try {
      const [kgRes, ontRes] = await Promise.all([ocrApi.getLibraryKg(), ocrApi.getLibraryOntology(false)])
      libraryKgGraph.value = kgRes.knowledge_graph
      libraryOntology.value = ontRes.ontology
    } catch (err: any) {
      showError(err?.message || '加载全局知识图谱失败')
    } finally {
      libraryKgLoading.value = false
    }
  }

  async function syncLibraryKg(mode: 'incremental' | 'rebuild' = 'incremental', evolveOntology = true, maxDocs = 24) {
    libraryKgLoading.value = true
    libraryKgProgress.value = { active: true, processed: 0, total: maxDocs, pct: 0, current_doc: '准备队列...' }
    let streamErr = ''
    try {
      await ocrApi.syncLibraryKgStream(
        { mode, evolve_ontology: evolveOntology, max_docs: maxDocs },
        {
          onProgress(p) {
            libraryKgProgress.value = {
              active: true,
              processed: p.processed ?? 0,
              total: p.total ?? 0,
              pct: p.pct ?? 0,
              current_doc: p.current_doc ?? '',
            }
          },
          onDone(res) {
            libraryKgGraph.value = res.knowledge_graph
            libraryOntology.value = res.ontology
          },
          onError(msg) {
            streamErr = msg
          },
        }
      )
      if (streamErr) showError(streamErr)
    } catch (err: any) {
      showError(err?.message || '同步更新全局知识图谱失败')
    } finally {
      libraryKgLoading.value = false
      libraryKgProgress.value = { active: false, processed: 0, total: 0, pct: 0, current_doc: '' }
    }
  }

  async function loadDocumentKg(force = false) {
    const doc = activeDocument.value
    if (!doc) return
    docKgLoading.value = true
    try {
      const res = await ocrApi.getDocumentKg(doc.id, force, true)
      if (activeDocument.value?.id === doc.id) {
        docKgGraph.value = res.knowledge_graph
      }
      if (force) {
        void loadLibraryKg()
      }
    } catch (err: any) {
      showError(err?.message || '单篇知识图谱提取失败')
    } finally {
      docKgLoading.value = false
    }
  }

  async function init() {
    setUnauthorizedHandler(() => {
      authenticated.value = false
      currentUser.value = null
      disconnectLive()
      resetUserScopedState()
    })
    try {
      const st = await ocrApi.getAuthStatus()
      authRequired.value = st.auth_required
      authenticated.value = st.authenticated
      currentUser.value = st.user ?? null
    } catch {
      authRequired.value = true
      authenticated.value = false
      currentUser.value = null
    } finally {
      authReady.value = true
    }
    if (authenticated.value) {
      await bootstrapWorkspace()
    }
  }

  async function login(username: string, password: string): Promise<boolean> {
    authLoading.value = true
    authError.value = ''
    try {
      const st = await ocrApi.login(username, password)
      authRequired.value = st.auth_required
      authenticated.value = st.authenticated
      currentUser.value = st.user ?? null
      if (authenticated.value) {
        resetUserScopedState()
        await bootstrapWorkspace()
      }
      return true
    } catch (err: any) {
      authError.value = err?.message || '登录失败'
      return false
    } finally {
      authLoading.value = false
    }
  }

  async function register(
    username: string,
    password: string,
    displayName = '',
    captchaId = '',
    captchaCode = '',
    agreedTerms = false
  ): Promise<boolean> {
    authLoading.value = true
    authError.value = ''
    try {
      const st = await ocrApi.register(username, password, displayName, captchaId, captchaCode, agreedTerms)
      authRequired.value = st.auth_required
      authenticated.value = st.authenticated
      currentUser.value = st.user ?? null
      if (authenticated.value) {
        resetUserScopedState()
        await bootstrapWorkspace()
      }
      return true
    } catch (err: any) {
      authError.value = err?.message || '注册失败'
      return false
    } finally {
      authLoading.value = false
    }
  }

  async function logout() {
    disconnectLive()
    try {
      const st = await ocrApi.logout()
      authRequired.value = st.auth_required
      authenticated.value = st.authenticated
    } catch {
      authenticated.value = false
    } finally {
      currentUser.value = null
      resetUserScopedState()
    }
  }

  async function updateDocMeta(
    docId: string,
    payload: { filename?: string; category?: string; country?: string; notes?: string }
  ) {
    const updated = await ocrApi.updateDocumentMeta(docId, payload)
    upsertDoc(updated)
    if (activeDocument.value?.id === docId) {
      Object.assign(activeDocument.value, updated)
    }
    return updated
  }

  async function loadAiProfiles() {
    try {
      aiProfiles.value = await ocrApi.listAiProfiles()
    } catch {
      // ignore on first load
    }
  }

  async function saveAiProfile(
    payload: {
      name: string
      provider_type?: string
      base_url: string
      api_key: string
      model_name: string
      description?: string
    },
    profileId?: string
  ) {
    const saved = profileId
      ? await ocrApi.updateAiProfile(profileId, payload)
      : await ocrApi.createAiProfile(payload)
    await loadAiProfiles()
    return saved
  }

  async function deleteAiProfile(profileId: string) {
    await ocrApi.deleteAiProfile(profileId)
    await Promise.all([loadAiProfiles(), refreshHealth()])
  }

  async function activateAiProfile(profileId: string) {
    await ocrApi.activateAiProfile(profileId)
    await Promise.all([loadAiProfiles(), refreshHealth()])
  }

  async function testAiProfile(
    payload: { base_url: string; api_key: string; model_name: string },
    profileId?: string
  ): Promise<AIProfileTestResult> {
    const res = profileId
      ? await ocrApi.testAiProfileSaved(profileId)
      : await ocrApi.testAiProfileRaw(payload)
    if (profileId) await loadAiProfiles()
    return res
  }

  async function loadRagHistory(sessionId?: string) {
    const sid = sessionId ?? activeRagSessionId.value
    try {
      ragMessages.value = await ocrApi.getRagHistory(sid || undefined)
    } catch {
      // ignore
    }
  }

  async function loadRagSessions() {
    try {
      const list = await ocrApi.getRagSessions()
      ragSessions.value = list
      if (!activeRagSessionId.value && list.length) {
        activeRagSessionId.value = list[0].id
      }
      if (activeRagSessionId.value) {
        await loadRagHistory(activeRagSessionId.value)
      } else {
        ragMessages.value = []
      }
    } catch {
      // ignore
    }
  }

  async function selectRagSession(sessionId: string) {
    activeRagSessionId.value = sessionId
    const found = ragSessions.value.find((s) => s.id === sessionId)
    if (found) {
      if (found.scope_mode === 'all' || found.scope_mode === 'selected' || found.scope_mode === 'current') {
        ragScopeMode.value = found.scope_mode
      }
      if (found.document_ids?.length) {
        ragSelectedDocIds.value = [...found.document_ids]
      }
    }
    await loadRagHistory(sessionId)
  }

  async function createNewRagSession() {
    const docIds =
      ragScopeMode.value === 'current' && activeDocument.value
        ? [activeDocument.value.id]
        : ragScopeMode.value === 'selected'
          ? [...ragSelectedDocIds.value]
          : []
    const created = await ocrApi.createRagSession({
      title: '新对话',
      scope_mode: ragScopeMode.value,
      document_ids: docIds,
    })
    ragSessions.value = [created, ...ragSessions.value]
    activeRagSessionId.value = created.id
    ragMessages.value = []
    return created
  }

  async function renameRagSession(sessionId: string, title: string) {
    const updated = await ocrApi.renameRagSession(sessionId, title)
    const idx = ragSessions.value.findIndex((s) => s.id === sessionId)
    if (idx >= 0) ragSessions.value[idx] = updated
    return updated
  }

  async function deleteRagSession(sessionId: string) {
    await ocrApi.deleteRagSession(sessionId)
    ragSessions.value = ragSessions.value.filter((s) => s.id !== sessionId)
    if (activeRagSessionId.value === sessionId) {
      activeRagSessionId.value = ragSessions.value[0]?.id || ''
      if (activeRagSessionId.value) {
        await loadRagHistory(activeRagSessionId.value)
      } else {
        ragMessages.value = []
      }
    }
  }

  async function uploadRagAttachments(files: File[]): Promise<RagAttachment[]> {
    return ocrApi.uploadRagAttachments(files)
  }

  async function loadRagSettings() {
    try {
      ragSettings.value = await ocrApi.getRagSettings()
    } catch {
      // ignore
    }
  }

  async function saveRagSettings(next?: Partial<RagSettings>) {
    const merged: RagSettings = { ...ragSettings.value, ...(next || {}) }
    ragSettings.value = await ocrApi.updateRagSettings(merged)
    return ragSettings.value
  }

  function openGlobalRag(scope?: 'all' | 'selected' | 'current', docIds?: string[]) {
    if (scope) ragScopeMode.value = scope
    if (docIds) ragSelectedDocIds.value = docIds
    ragOpen.value = true
  }

  async function sendGlobalRag(question: string, attachments: RagAttachment[] = []) {
    const q = question.trim() || (attachments.length ? '请结合馆藏文献深度分析我上传的附件内容' : '')
    if (!q && !attachments.length) return
    let docIds: string[] = []
    if (ragScopeMode.value === 'current' && activeDocument.value) {
      docIds = [activeDocument.value.id]
    } else if (ragScopeMode.value === 'selected') {
      docIds = [...ragSelectedDocIds.value]
    }
    const userId = `rag-u-${Date.now()}`
    const botId = `rag-a-${Date.now()}`
    ragMessages.value.push(
      {
        id: userId,
        session_id: activeRagSessionId.value,
        role: 'user',
        content: q,
        scope_mode: ragScopeMode.value,
        document_ids: docIds,
        citations: [],
        attachments: [...attachments],
        model_label: '',
        created_at: new Date().toISOString(),
      },
      {
        id: botId,
        session_id: activeRagSessionId.value,
        role: 'assistant',
        content: '',
        scope_mode: ragScopeMode.value,
        document_ids: docIds,
        citations: [],
        rag_trace: { agent_steps: [] },
        model_label: systemStatus.value?.active_ai_label || '',
        created_at: new Date().toISOString(),
      }
    )
    ragSending.value = true
    streamingRagId.value = botId

    const findBot = () => ragMessages.value.find((m) => m.id === botId)
    try {
      await ocrApi.streamGlobalRag(
        {
          question: q,
          session_id: activeRagSessionId.value,
          scope_mode: ragScopeMode.value,
          document_ids: docIds,
          attachments,
          rag_settings: ragSettings.value,
        },
        {
          onSession(sess) {
            activeRagSessionId.value = sess.id
            const idx = ragSessions.value.findIndex((s) => s.id === sess.id)
            if (idx >= 0) ragSessions.value[idx] = sess
            else ragSessions.value = [sess, ...ragSessions.value]
          },
          onAgentStep(step) {
            const bot = findBot()
            if (!bot) return
            const curTrace = { ...(bot.rag_trace || {}) }
            const steps = [...(curTrace.agent_steps || [])]
            const idx = steps.findIndex((s) => s.step === step.step)
            if (idx >= 0) steps[idx] = step
            else steps.push(step)
            curTrace.agent_steps = steps
            if (step.intent) curTrace.agent_intent = step.intent
            bot.rag_trace = curTrace
          },
          onTrace(trace) {
            const bot = findBot()
            if (bot) bot.rag_trace = trace
          },
          onCitations(cites) {
            const bot = findBot()
            if (bot) bot.citations = cites
          },
          onDelta(delta) {
            const bot = findBot()
            if (bot) bot.content += delta
          },
          onDone(saved) {
            const idx = ragMessages.value.findIndex((m) => m.id === botId)
            if (idx >= 0) ragMessages.value[idx] = saved
            void loadRagSessionsListOnly()
          },
          onError(msg) {
            const bot = findBot()
            if (bot && !bot.content) {
              bot.content = `⚠️ ${msg}`
            }
            showError(msg)
          },
        }
      )
    } catch (err: any) {
      const bot = findBot()
      if (bot && !bot.content) {
        ragMessages.value = ragMessages.value.filter((m) => m.id !== botId)
      }
      showError(err?.message || '全局检索问答失败')
    } finally {
      ragSending.value = false
      streamingRagId.value = null
    }
  }

  async function loadRagSessionsListOnly() {
    try {
      ragSessions.value = await ocrApi.getRagSessions()
    } catch {
      // ignore
    }
  }

  async function clearGlobalRag() {
    await ocrApi.clearRagHistory(activeRagSessionId.value || undefined)
    ragMessages.value = []
    await loadRagSessionsListOnly()
  }

  async function updateSystemPrefs(payload: {
    auto_release_vram?: boolean
    vram_idle_seconds?: number
  }) {
    systemStatus.value = await ocrApi.updateSystemPreferences(payload)
  }

  async function releaseVramNow(scope: 'all' | 'vllm' | 'layout' | 'ollama' = 'all'): Promise<VramReleaseResult> {
    const res = await ocrApi.releaseVram(scope)
    await refreshHealth()
    return res
  }

  return {
    systemStatus,
    authReady,
    authRequired,
    authenticated,
    currentUser,
    isAdmin,
    authLoading,
    authError,
    login,
    register,
    logout,
    documents,
    filteredSidebarDocs,
    filteredLibraryDocs,
    availableLanguages,
    availableCountries,
    availableCategories,
    sidebarFilter,
    libCategory,
    aiProfiles,
    ragOpen,
    ragScopeMode,
    ragSelectedDocIds,
    ragSessions,
    activeRagSessionId,
    ragMessages,
    ragSending,
    streamingRagId,
    ragSettings,
    loadAiProfiles,
    saveAiProfile,
    deleteAiProfile,
    activateAiProfile,
    testAiProfile,
    loadRagHistory,
    loadRagSessions,
    selectRagSession,
    createNewRagSession,
    renameRagSession,
    deleteRagSession,
    uploadRagAttachments,
    loadRagSettings,
    saveRagSettings,
    openGlobalRag,
    sendGlobalRag,
    clearGlobalRag,
    updateDocMeta,
    updateSystemPrefs,
    releaseVramNow,
    activeDocument,
    activePageIndex,
    currentPage,
    activeProcessing,
    resumableCount,
    hoveredBlockId,
    focusedBlockId,
    workspaceZoom,
    scrollSyncState,
    emitScrollSync,
    exportPresetSections,
    view,
    sidebarOpen,
    configDrawerOpen,
    mobilePane,
    imageKind,
    resultTab,
    reader,
    preprocessMode,
    uploading,
    uploadStatusText,
    uploadSummaryText,
    ignoredFiles,
    errorMessage,
    selectedIds,
    sidebarSearch,
    libQuery,
    libLanguage,
    libCountry,
    libDatePreset,
    libDateFrom,
    libDateTo,
    libSearchHits,
    libSearching,
    docSearchQuery,
    docSearchHits,
    docSearchCursor,
    summaryScope,
    summariesByScope,
    summaryLoading,
    docGeoMap,
    docGeoLoading,
    libraryGeoAtlas,
    libraryAtlasLoading,
    docKgGraph,
    docKgLoading,
    libraryKgGraph,
    libraryKgLoading,
    libraryKgProgress,
    libraryOntology,
    ontologyLoading,
    liaozhaiDataset,
    liaozhaiLoading,
    liaozhaiUploading,
    chatMessages,
    chatSending,
    streamingMsgId,
    exportOpen,
    exportTargetIds,
    init,
    showError,
    loadDocuments,
    runLibrarySearch,
    runDocSearch,
    stepDocSearch,
    jumpToSearchHit,
    openDocument,
    goHome,
    openLibrary,
    openSettings,
    uploadFiles,
    saveBlockEdit,
    triggerTranslate,
    generateSummaries,
    loadDocumentGeoMap,
    loadLibraryGeoAtlas,
    loadLiaozhaiDataset,
    uploadLiaozhaiDataset,
    resetLiaozhaiDataset,
    loadLibraryOntology,
    saveLibraryOntology,
    loadLibraryKg,
    syncLibraryKg,
    loadDocumentKg,
    sendChat,
    clearChat,
    reprocess,
    pauseDocument,
    resumeDocument,
    pauseAllTasks,
    resumeAllTasks,
    removeDocument,
    toggleSelected,
    openExport,
    focusBlock,
  }
})
