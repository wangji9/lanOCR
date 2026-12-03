import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { ocrApi } from '@/api/client'
import type {
  BlockItem,
  ChatMessage,
  DocumentDetail,
  DocumentSearchHit,
  DocumentSummary,
  PreprocessMode,
  SearchHit,
  SummaryItem,
  SummaryScope,
  SystemStatus,
} from '@/types/ocr'

export interface ReaderSettings {
  fontPreset: 'serif' | 'sans' | 'kai'
  fontSizePt: number
  lineHeight: number
  paperTheme: 'white' | 'ivory' | 'slate'
  showLanguageTags: boolean
  showInlineTranslation: boolean
}

export type WorkspaceTab = 'doc' | 'translate' | 'json' | 'edit' | 'summary' | 'chat'

export const useOcrStore = defineStore('ocr', () => {
  const systemStatus = ref<SystemStatus | null>(null)
  const documents = ref<DocumentSummary[]>([])
  const activeDocument = ref<DocumentDetail | null>(null)
  const activePageIndex = ref(0)

  // Hover / focus linkage across Source, OCR, and Translation panes
  const hoveredBlockId = ref<string | null>(null)
  const focusedBlockId = ref<string | null>(null)

  // Layout state
  const view = ref<'home' | 'library' | 'workspace' | 'settings'>('home')
  const sidebarOpen = ref(typeof window !== 'undefined' ? window.innerWidth >= 1100 : true)
  const configDrawerOpen = ref(false)
  const mobilePane = ref<'source' | 'result'>('source')

  const imageKind = ref<'preprocessed' | 'original'>('preprocessed')
  const resultTab = ref<WorkspaceTab>('doc')
  const reader = ref<ReaderSettings>({
    fontPreset: 'serif',
    fontSizePt: 15,
    lineHeight: 1.8,
    paperTheme: 'white',
    showLanguageTags: false,
    showInlineTranslation: true,
  })

  const preprocessMode = ref<PreprocessMode>('auto')
  const uploading = ref(false)
  const errorMessage = ref('')
  const selectedIds = ref<string[]>([])

  // Sidebar & Library filters
  const sidebarSearch = ref('')
  const libQuery = ref('')
  const libLanguage = ref('')
  const libCountry = ref('')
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

  const chatMessages = ref<ChatMessage[]>([])
  const chatSending = ref(false)
  const streamingMsgId = ref<string | null>(null)

  const exportOpen = ref(false)
  const exportTargetIds = ref<string[]>([])

  let eventSource: EventSource | null = null
  let healthTimer: number | null = null
  let errorTimer: number | null = null

  const filteredSidebarDocs = computed(() => {
    const q = sidebarSearch.value.trim().toLowerCase()
    if (!q) return documents.value
    return documents.value.filter((d) => d.filename.toLowerCase().includes(q))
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
      const day = (d.created_at || '').slice(0, 10)
      if (from && day < from) return false
      if (to && day > to) return false
      if (q && !d.filename.toLowerCase().includes(q) && !(d.country || '').toLowerCase().includes(q)) {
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
    () => documents.value.filter((d) => d.status === 'processing' || d.status === 'queued').length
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
      if (window.innerWidth < 1100) sidebarOpen.value = false
      loadDocumentExtras(docId)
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
    view.value = 'settings'
    configDrawerOpen.value = false
    if (window.innerWidth < 1100) sidebarOpen.value = false
  }

  async function uploadFiles(files: File[], country = '') {
    if (!files.length) return
    uploading.value = true
    try {
      const batch = await ocrApi.uploadDocuments(files, preprocessMode.value, '默认文档集', country)
      await loadDocuments()
      if (batch.documents?.length) {
        await openDocument(batch.documents[0].id)
      }
    } catch (err: any) {
      showError(err?.message || '上传失败')
    } finally {
      uploading.value = false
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

  function openExport(ids: string[]) {
    if (!ids.length) return
    exportTargetIds.value = ids
    exportOpen.value = true
  }

  function focusBlock(id: string) {
    focusedBlockId.value = id
  }

  function connectEvents() {
    if (eventSource) return
    eventSource = ocrApi.subscribeEvents((ev) => {
      if (!ev?.document) return
      upsertDoc(ev.document)
      const active = activeDocument.value
      if (active && active.id === ev.document.id) {
        if (ev.type === 'doc_completed' || ev.type === 'doc_failed' || ev.type === 'doc_translated') {
          reloadActive()
          loadDocumentExtras(active.id)
        } else if (ev.type === 'doc_summaries_ready') {
          loadDocumentExtras(active.id)
        } else {
          Object.assign(active, ev.document)
        }
      }
    })
    eventSource.onerror = () => {
      eventSource?.close()
      eventSource = null
      window.setTimeout(connectEvents, 3000)
    }
  }

  async function init() {
    await Promise.all([refreshHealth(), loadDocuments()])
    connectEvents()
    if (!healthTimer) healthTimer = window.setInterval(refreshHealth, 15000)
  }

  return {
    systemStatus,
    documents,
    filteredSidebarDocs,
    filteredLibraryDocs,
    availableLanguages,
    availableCountries,
    activeDocument,
    activePageIndex,
    currentPage,
    activeProcessing,
    hoveredBlockId,
    focusedBlockId,
    view,
    sidebarOpen,
    configDrawerOpen,
    mobilePane,
    imageKind,
    resultTab,
    reader,
    preprocessMode,
    uploading,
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
    sendChat,
    clearChat,
    reprocess,
    removeDocument,
    toggleSelected,
    openExport,
    focusBlock,
  }
})
