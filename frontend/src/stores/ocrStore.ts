import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { ocrApi } from '@/api/client'
import type {
  BlockItem,
  DocumentDetail,
  DocumentSummary,
  PreprocessMode,
  SystemStatus,
} from '@/types/ocr'

export interface ReaderSettings {
  fontPreset: 'sans' | 'serif' | 'kai'
  fontSizePt: number
  lineHeight: number
  paperTheme: 'white' | 'ivory' | 'slate'
  showLanguageTags: boolean
}

export const useOcrStore = defineStore('ocr', () => {
  const systemStatus = ref<SystemStatus | null>(null)
  const documents = ref<DocumentSummary[]>([])
  const activeDocument = ref<DocumentDetail | null>(null)
  const activePageIndex = ref(0)

  // Hover / focus linkage between source and result
  const hoveredBlockId = ref<string | null>(null)
  const focusedBlockId = ref<string | null>(null)
  const focusOrigin = ref<'source' | 'result' | null>(null)

  // Layout state
  const view = ref<'home' | 'workspace' | 'settings'>('home')
  const sidebarOpen = ref(typeof window !== 'undefined' ? window.innerWidth >= 1100 : true)
  const configDrawerOpen = ref(false)
  const mobilePane = ref<'source' | 'result'>('source')

  const imageKind = ref<'preprocessed' | 'original'>('preprocessed')
  const resultTab = ref<'doc' | 'json'>('doc')
  const reader = ref<ReaderSettings>({
    fontPreset: 'sans',
    fontSizePt: 15,
    lineHeight: 1.8,
    paperTheme: 'white',
    showLanguageTags: false,
  })

  const preprocessMode = ref<PreprocessMode>('auto')
  const uploading = ref(false)
  const errorMessage = ref('')
  const searchQuery = ref('')
  const selectedIds = ref<string[]>([])

  const exportOpen = ref(false)
  const exportTargetIds = ref<string[]>([])

  let eventSource: EventSource | null = null
  let healthTimer: number | null = null
  let errorTimer: number | null = null

  const filteredDocuments = computed(() => {
    const q = searchQuery.value.trim().toLowerCase()
    if (!q) return documents.value
    return documents.value.filter((d) => d.filename.toLowerCase().includes(q))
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

  async function openDocument(docId: string) {
    try {
      const detail = await ocrApi.getDocument(docId)
      activeDocument.value = detail
      activePageIndex.value = 0
      hoveredBlockId.value = null
      focusedBlockId.value = null
      view.value = 'workspace'
      if (window.innerWidth < 1100) sidebarOpen.value = false
    } catch (err: any) {
      showError(err?.message || '文档加载失败')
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

  function openSettings() {
    view.value = 'settings'
    configDrawerOpen.value = false
    if (window.innerWidth < 1100) sidebarOpen.value = false
  }

  async function uploadFiles(files: File[]) {
    if (!files.length) return
    uploading.value = true
    try {
      const batch = await ocrApi.uploadDocuments(files, preprocessMode.value, '默认文档集')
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

  async function saveBlockEdit(blockId: string, content: string) {
    const doc = activeDocument.value
    if (!doc) return
    const updated = await ocrApi.updateBlock(doc.id, blockId, content)
    for (const p of doc.pages) {
      const target = p.blocks.find((b: BlockItem) => b.id === blockId)
      if (target) target.edited_content = updated.edited_content
    }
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

  function focusBlock(id: string, origin: 'source' | 'result') {
    focusedBlockId.value = id
    focusOrigin.value = origin
  }

  function connectEvents() {
    if (eventSource) return
    eventSource = ocrApi.subscribeEvents((ev) => {
      if (!ev?.document) return
      upsertDoc(ev.document)
      const active = activeDocument.value
      if (active && active.id === ev.document.id) {
        if (ev.type === 'doc_completed' || ev.type === 'doc_failed') {
          reloadActive()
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
    filteredDocuments,
    activeDocument,
    activePageIndex,
    currentPage,
    activeProcessing,
    hoveredBlockId,
    focusedBlockId,
    focusOrigin,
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
    searchQuery,
    selectedIds,
    exportOpen,
    exportTargetIds,
    init,
    showError,
    loadDocuments,
    openDocument,
    goHome,
    openSettings,
    uploadFiles,
    saveBlockEdit,
    reprocess,
    removeDocument,
    toggleSelected,
    openExport,
    focusBlock,
  }
})
