import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { ocrApi } from '@/api/client'
import type {
  DocumentDetail,
  DocumentSummary,
  PreprocessMode,
  ResultViewMode,
  SystemStatus,
  TypographyConfig,
} from '@/types/ocr'

export const useOcrStore = defineStore('ocr', () => {
  const systemStatus = ref<SystemStatus | null>(null)
  const documents = ref<DocumentSummary[]>([])
  const activeDocument = ref<DocumentDetail | null>(null)
  const activePageIndex = ref<number>(0)
  const activeBlockId = ref<string | null>(null)
  const hoveredBlockId = ref<string | null>(null)

  const selectedDocIds = ref<string[]>([])
  const uploading = ref(false)
  const errorBanner = ref('')

  // Filters
  const searchQuery = ref('')
  const statusFilter = ref('')
  const languageFilter = ref('')

  // Viewer states
  const imageKind = ref<'original' | 'preprocessed'>('preprocessed')
  const showOverlays = ref(true)
  const resultViewMode = ref<ResultViewMode>('reading')
  const typography = ref<TypographyConfig>({
    serifPreset: 'classic',
    fontSizePt: 15,
    lineHeight: 1.85,
    letterSpacing: 'normal',
    paperTheme: 'ivory',
    showLanguageTags: true,
    showBlockBorders: false,
  })

  // Export modal state
  const exportModalOpen = ref(false)
  const exportTargetIds = ref<string[]>([])

  let eventSource: EventSource | null = null
  let healthTimer: number | null = null

  const filteredDocuments = computed(() => {
    return documents.value.filter((d) => {
      if (statusFilter.value && d.status !== statusFilter.value) return false
      if (
        languageFilter.value &&
        d.primary_language !== languageFilter.value &&
        !d.languages.some((l) => l.code === languageFilter.value)
      ) {
        return false
      }
      if (
        searchQuery.value.trim() &&
        !d.filename.toLowerCase().includes(searchQuery.value.trim().toLowerCase()) &&
        !d.category.toLowerCase().includes(searchQuery.value.trim().toLowerCase())
      ) {
        return false
      }
      return true
    })
  })

  const availableLanguages = computed(() => {
    const map = new Map<string, { code: string; name: string; native: string }>()
    for (const d of documents.value) {
      for (const l of d.languages) {
        if (!map.has(l.code)) {
          map.set(l.code, { code: l.code, name: l.name, native: l.native })
        }
      }
    }
    return Array.from(map.values())
  })

  const overallStats = computed(() => {
    const total = documents.value.length
    const completed = documents.value.filter((d) => d.status === 'completed').length
    const processing = documents.value.filter((d) => d.status === 'processing' || d.status === 'queued').length
    const failed = documents.value.filter((d) => d.status === 'failed').length
    const progress =
      total === 0
        ? 0
        : Math.round(documents.value.reduce((acc, d) => acc + (Number(d.progress) || 0), 0) / total)
    return { total, completed, processing, failed, progress }
  })

  const currentPage = computed(() => {
    if (!activeDocument.value || activeDocument.value.pages.length === 0) return null
    const idx = Math.min(activePageIndex.value, activeDocument.value.pages.length - 1)
    return activeDocument.value.pages[idx] || null
  })

  async function refreshHealth() {
    try {
      systemStatus.value = await ocrApi.getSystemHealth()
    } catch {
      // keep previous status
    }
  }

  async function loadDocuments() {
    try {
      documents.value = await ocrApi.listDocuments()
      if (!activeDocument.value && documents.value.length > 0) {
        const firstDone = documents.value.find((d) => d.status === 'completed') || documents.value[0]
        await selectDocument(firstDone.id)
      }
    } catch (err: any) {
      errorBanner.value = err?.message || '文档列表加载失败'
    }
  }

  async function selectDocument(docId: string) {
    try {
      const detail = await ocrApi.getDocument(docId)
      activeDocument.value = detail
      activePageIndex.value = 0
      activeBlockId.value = null
      hoveredBlockId.value = null
    } catch (err: any) {
      errorBanner.value = err?.message || '文档详情加载失败'
    }
  }

  async function uploadFiles(files: File[], preprocessMode: PreprocessMode, category: string) {
    if (!files.length) return
    uploading.value = true
    errorBanner.value = ''
    try {
      const batch = await ocrApi.uploadDocuments(files, preprocessMode, category)
      await loadDocuments()
      if (batch.documents && batch.documents.length > 0) {
        await selectDocument(batch.documents[0].id)
      }
    } catch (err: any) {
      errorBanner.value = err?.message || '上传失败'
    } finally {
      uploading.value = false
    }
  }

  async function saveBlockEdit(blockId: string, newContent: string) {
    if (!activeDocument.value) return
    const updated = await ocrApi.updateBlock(activeDocument.value.id, blockId, newContent)
    for (const p of activeDocument.value.pages) {
      const target = p.blocks.find((b) => b.id === blockId)
      if (target) {
        target.edited_content = updated.edited_content
      }
    }
  }

  async function reprocessDocument(docId: string, mode?: PreprocessMode) {
    errorBanner.value = ''
    try {
      const updated = await ocrApi.reprocessDocument(docId, mode)
      upsertDocInList(updated)
    } catch (err: any) {
      errorBanner.value = err?.message || '重新识别失败'
    }
  }

  async function deleteDocument(docId: string) {
    try {
      await ocrApi.deleteDocument(docId)
      documents.value = documents.value.filter((d) => d.id !== docId)
      selectedDocIds.value = selectedDocIds.value.filter((id) => id !== docId)
      if (activeDocument.value?.id === docId) {
        activeDocument.value = null
        if (documents.value.length > 0) {
          await selectDocument(documents.value[0].id)
        }
      }
    } catch (err: any) {
      errorBanner.value = err?.message || '删除失败'
    }
  }

  function upsertDocInList(doc: DocumentSummary) {
    const idx = documents.value.findIndex((d) => d.id === doc.id)
    if (idx >= 0) {
      documents.value[idx] = doc
    } else {
      documents.value.unshift(doc)
    }
  }

  function toggleDocSelection(docId: string) {
    if (selectedDocIds.value.includes(docId)) {
      selectedDocIds.value = selectedDocIds.value.filter((id) => id !== docId)
    } else {
      selectedDocIds.value.push(docId)
    }
  }

  function openExportFor(ids: string[]) {
    exportTargetIds.value = ids
    exportModalOpen.value = true
  }

  function connectEvents() {
    if (eventSource) return
    eventSource = ocrApi.subscribeEvents((ev) => {
      if (ev?.document) {
        upsertDocInList(ev.document)
        if (activeDocument.value && activeDocument.value.id === ev.document.id) {
          Object.assign(activeDocument.value, ev.document)
          if (ev.type === 'doc_completed' || ev.type === 'doc_failed') {
            selectDocument(ev.document.id)
          }
        }
      }
    })
    eventSource.onerror = () => {
      eventSource?.close()
      eventSource = null
      window.setTimeout(() => connectEvents(), 3000)
    }
  }

  async function init() {
    await Promise.all([refreshHealth(), loadDocuments()])
    connectEvents()
    if (!healthTimer) {
      healthTimer = window.setInterval(() => refreshHealth(), 10000)
    }
  }

  return {
    systemStatus,
    documents,
    filteredDocuments,
    availableLanguages,
    overallStats,
    activeDocument,
    activePageIndex,
    activeBlockId,
    hoveredBlockId,
    currentPage,
    selectedDocIds,
    uploading,
    errorBanner,
    searchQuery,
    statusFilter,
    languageFilter,
    imageKind,
    showOverlays,
    resultViewMode,
    typography,
    exportModalOpen,
    exportTargetIds,
    init,
    refreshHealth,
    loadDocuments,
    selectDocument,
    uploadFiles,
    saveBlockEdit,
    reprocessDocument,
    deleteDocument,
    toggleDocSelection,
    openExportFor,
  }
})
