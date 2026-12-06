<template>
  <main class="home">
    <div class="hero">
      <h1>文澜智析 · 多语种文档智能解析</h1>

      <input
        ref="inputRef"
        type="file"
        multiple
        accept=".pdf,.png,.jpg,.jpeg,.webp,.bmp,.tif,.tiff,.docx,.doc"
        hidden
        @click.stop
        @change="onFileChange"
      />
      <input
        ref="folderInputRef"
        type="file"
        webkitdirectory
        directory
        multiple
        hidden
        @click.stop
        @change="onFolderChange"
      />

      <div
        class="dropcard"
        :class="{ drag: dragging }"
        @dragover.prevent="dragging = true"
        @dragleave.prevent="dragging = false"
        @drop.prevent="onDrop"
        @click="pickFiles"
      >
        <div class="upload-icon">
          <Icon name="upload" :size="28" />
        </div>

        <div class="drop-title">
          {{ store.uploading ? (store.uploadStatusText || '正在上传并分发解析...') : '点击或拖拽文档 / 文件夹至此开始解析' }}
        </div>

        <div class="format-line">支持 PDF · 图片 · Word，支持递归导入多层子文件夹，自动忽略非文档文件并跳过已完成文档</div>

        <div v-if="importNotice || store.uploadSummaryText || store.ignoredFiles.length" class="import-notice-wrap" @click.stop>
          <div class="import-notice">
            <span>{{ store.uploadSummaryText || importNotice || `本次导入自动忽略 ${store.ignoredFiles.length} 个非文档文件` }}</span>
            <button
              v-if="store.ignoredFiles.length"
              type="button"
              class="btn btn-sm ignored-toggle"
              @click.stop="showIgnored = !showIgnored"
            >
              {{ showIgnored ? '收起被忽略文件' : `查看被忽略文件明细（${store.ignoredFiles.length}）` }}
            </button>
          </div>

          <div v-if="showIgnored && store.ignoredFiles.length" class="ignored-panel">
            <div class="ignored-summary">
              <button
                type="button"
                class="ext-chip"
                :class="{ active: ignoredExtFilter === '' }"
                @click="ignoredExtFilter = ''"
              >
                全部（{{ store.ignoredFiles.length }}）
              </button>
              <button
                v-for="g in ignoredGroups"
                :key="g.ext"
                type="button"
                class="ext-chip"
                :class="{ active: ignoredExtFilter === g.ext }"
                @click="ignoredExtFilter = ignoredExtFilter === g.ext ? '' : g.ext"
              >
                {{ g.ext }} · {{ g.count }} 个
              </button>
            </div>

            <div class="ignored-search-row">
              <input
                v-model="ignoredSearch"
                class="input ignored-search"
                placeholder="筛选被忽略的文件路径或名称..."
              />
              <span class="ignored-cnt">匹配 {{ filteredIgnored.length }} 个</span>
            </div>

            <ul class="ignored-list">
              <li v-for="(item, idx) in visibleIgnored" :key="`${item.path}-${idx}`" class="ignored-item">
                <span class="ig-path" :title="item.path">{{ item.path }}</span>
                <span class="ig-reason">{{ item.reason }}</span>
              </li>
            </ul>

            <button
              v-if="filteredIgnored.length > ignoredLimit"
              type="button"
              class="btn btn-sm ignored-more"
              @click="ignoredLimit += 300"
            >
              加载更多（已显示 {{ visibleIgnored.length }} / {{ filteredIgnored.length }}）
            </button>
          </div>
        </div>

        <div class="controls-row" @click.stop>
          <select v-model="store.preprocessMode" class="select" aria-label="预处理模式">
            <option value="auto">预处理：自动判定</option>
            <option value="photo">预处理：拍摄图矫正</option>
            <option value="scan">预处理：扫描件增强</option>
            <option value="electronic">预处理：电子版渲染</option>
            <option value="none">预处理：保留原图</option>
          </select>

          <button type="button" class="btn btn-primary" :disabled="store.uploading" @click.stop="pickFiles">
            <Icon name="plus" :size="18" />
            选择多份文档
          </button>
          <button type="button" class="btn" :disabled="store.uploading" @click.stop="pickFolder">
            <Icon name="folder" :size="18" />
            选择文件夹
          </button>
        </div>
      </div>

      <section v-if="recentDocs.length" class="recent-section">
        <div class="recent-head">
          <h2>最近解析文档</h2>
          <div style="display:flex;gap:10px;align-items:center;">
            <button class="btn" @click="store.openLibrary()">
              <Icon name="library" :size="18" />
              进入个人图书馆
            </button>
            <button
              v-if="store.selectedIds.length"
              class="btn btn-primary"
              @click="store.openExport(store.selectedIds)"
            >
              <Icon name="download" :size="18" />
              批量导出（{{ store.selectedIds.length }}）
            </button>
          </div>
        </div>

        <div class="doc-grid">
          <article
            v-for="doc in recentDocs"
            :key="doc.id"
            class="doc-tile"
            @click="store.openDocument(doc.id)"
          >
            <div class="tile-top">
              <Icon name="file" :size="20" class="tile-icon" />
              <span class="tile-name" :title="doc.filename">{{ doc.filename }}</span>
            </div>
            <div class="tile-meta-line">
              <span>{{ doc.page_count }} 页</span>
              <span v-if="doc.languages.length"> · {{ doc.languages[0].name }}</span>
              <span v-else> · {{ STATUS_ZH[doc.status] || doc.status }}</span>
            </div>
            <div v-if="doc.status === 'processing' || doc.status === 'queued'" class="progress">
              <i :style="{ width: `${doc.progress}%` }" />
            </div>
          </article>
        </div>
      </section>
    </div>
  </main>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import { useOcrStore } from '@/stores/ocrStore'
import { STATUS_ZH } from '@/types/ocr'

const store = useOcrStore()
const inputRef = ref<HTMLInputElement | null>(null)
const folderInputRef = ref<HTMLInputElement | null>(null)
const dragging = ref(false)
const importNotice = ref('')
const showIgnored = ref(false)
const ignoredExtFilter = ref('')
const ignoredSearch = ref('')
const ignoredLimit = ref(300)

const SUPPORTED_EXTS = new Set(['.pdf', '.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tif', '.tiff', '.docx', '.doc'])

const recentDocs = computed(() => store.documents.slice(0, 9))

const ignoredGroups = computed(() => {
  const counts = new Map<string, number>()
  for (const item of store.ignoredFiles) {
    counts.set(item.ext, (counts.get(item.ext) || 0) + 1)
  }
  return Array.from(counts.entries())
    .map(([ext, count]) => ({ ext, count }))
    .sort((a, b) => b.count - a.count)
})

const filteredIgnored = computed(() => {
  const q = ignoredSearch.value.trim().toLowerCase()
  return store.ignoredFiles.filter((it) => {
    if (ignoredExtFilter.value && it.ext !== ignoredExtFilter.value) return false
    if (q && !it.path.toLowerCase().includes(q) && !it.reason.toLowerCase().includes(q)) return false
    return true
  })
})

const visibleIgnored = computed(() => filteredIgnored.value.slice(0, ignoredLimit.value))

function pickFiles() {
  if (inputRef.value) {
    inputRef.value.value = ''
    inputRef.value.click()
  }
}

function pickFolder() {
  if (folderInputRef.value) {
    folderInputRef.value.value = ''
    folderInputRef.value.click()
  }
}

function inspectFileSupport(file: File): { supported: boolean; ext: string; reason: string } {
  const name = (file.name || '').trim()
  if (!name) return { supported: false, ext: '(空文件名)', reason: '空文件名' }
  if (name.startsWith('.')) return { supported: false, ext: '隐藏文件', reason: '系统/隐藏文件' }
  if (name.startsWith('~$')) return { supported: false, ext: '~$临时文件', reason: 'Office 临时锁文件' }
  const dot = name.lastIndexOf('.')
  if (dot < 0) return { supported: false, ext: '无扩展名', reason: '无扩展名' }
  const ext = name.slice(dot).toLowerCase()
  if (SUPPORTED_EXTS.has(ext)) return { supported: true, ext, reason: '' }
  return { supported: false, ext, reason: `未支持格式 (${ext})` }
}

async function handleCollectedFiles(allFiles: File[], folderLabel = '') {
  const valid: File[] = []
  const ignored: Array<{ path: string; name: string; ext: string; reason: string }> = []
  for (const f of allFiles) {
    const chk = inspectFileSupport(f)
    if (chk.supported) {
      valid.push(f)
    } else {
      const rel = (f as File & { webkitRelativePath?: string }).webkitRelativePath || f.name
      ignored.push({ path: rel, name: f.name, ext: chk.ext, reason: chk.reason })
    }
  }
  store.ignoredFiles = ignored
  showIgnored.value = ignored.length > 0 && !valid.length
  ignoredExtFilter.value = ''
  ignoredSearch.value = ''
  ignoredLimit.value = 300

  const skipped = ignored.length
  if (!valid.length) {
    importNotice.value = skipped > 0 ? `已扫描 ${allFiles.length} 个文件，均被判定为非支持文档格式` : ''
    store.showError('所选文件夹中未发现可解析的文档文件（仅支持 PDF / Word / 图片）')
    return
  }
  importNotice.value =
    skipped > 0
      ? `已提取 ${valid.length} 份文档，自动忽略 ${skipped} 个非文档文件`
      : `已提取 ${valid.length} 份文档准备解析`
  const category = folderLabel || '默认文档集'
  await store.uploadFiles(valid, '', category)
}

function onFileChange(ev: Event) {
  const target = ev.target as HTMLInputElement
  if (target.files?.length) {
    handleCollectedFiles(Array.from(target.files))
  }
  target.value = ''
}

function onFolderChange(ev: Event) {
  const target = ev.target as HTMLInputElement
  if (target.files?.length) {
    const raw = Array.from(target.files)
    const rel = (raw[0] as File & { webkitRelativePath?: string }).webkitRelativePath || ''
    const rootFolder = rel.includes('/') ? rel.split('/')[0] : '文件夹导入'
    handleCollectedFiles(raw, rootFolder)
  }
  target.value = ''
}

async function collectEntryFiles(entry: any, prefix = ''): Promise<File[]> {
  if (!entry) return []
  if (entry.isFile) {
    return new Promise((resolve) => {
      entry.file(
        (file: File) => {
          const relPath = prefix ? `${prefix}/${file.name}` : file.name
          try {
            Object.defineProperty(file, 'webkitRelativePath', { value: relPath, configurable: true })
          } catch {
            // ignore readonly fallback
          }
          resolve([file])
        },
        () => resolve([])
      )
    })
  }
  if (entry.isDirectory) {
    const reader = entry.createReader()
    const subEntries: any[] = []
    const readBatch = (): Promise<any[]> =>
      new Promise((resolve) => reader.readEntries(resolve, () => resolve([])))
    while (true) {
      const batch = await readBatch()
      if (!batch.length) break
      subEntries.push(...batch)
    }
    const nextPrefix = prefix ? `${prefix}/${entry.name}` : entry.name
    const nested = await Promise.all(subEntries.map((sub) => collectEntryFiles(sub, nextPrefix)))
    return nested.flat()
  }
  return []
}

async function onDrop(ev: DragEvent) {
  dragging.value = false
  const items = ev.dataTransfer?.items
  if (items?.length && typeof items[0]?.webkitGetAsEntry === 'function') {
    const entries = Array.from(items)
      .map((it) => it.webkitGetAsEntry())
      .filter(Boolean)
    const dirEntry = entries.find((en: any) => en?.isDirectory)
    const collected = (await Promise.all(entries.map((en) => collectEntryFiles(en)))).flat()
    if (collected.length) {
      await handleCollectedFiles(collected, dirEntry ? String(dirEntry.name || '文件夹导入') : '')
      return
    }
  }
  if (ev.dataTransfer?.files?.length) {
    await handleCollectedFiles(Array.from(ev.dataTransfer.files))
  }
}
</script>

<style scoped>
.home {
  flex: 1;
  min-width: 0;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-start;
  padding: clamp(28px, 6vh, 68px) clamp(16px, 4vw, 48px) 40px;
  background:
    radial-gradient(60% 55% at 18% 22%, rgba(52, 86, 209, 0.14) 0%, rgba(52, 86, 209, 0) 70%),
    radial-gradient(50% 55% at 86% 24%, rgba(56, 139, 253, 0.13) 0%, rgba(56, 139, 253, 0) 72%),
    linear-gradient(180deg, #f3f7ff 0%, #f5f6f8 65%, #f5f6f8 100%);
}

.hero {
  width: 100%;
  max-width: 980px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 28px;
}

.hero h1 {
  text-align: center;
  background: linear-gradient(90deg, #1b4be0 0%, #3456d1 52%, #5c4de1 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}

.dropcard {
  width: 100%;
  max-width: 780px;
  padding: 40px 30px;
  border: 1.5px dashed var(--c-border-strong);
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.92);
  backdrop-filter: blur(10px);
  box-shadow: var(--shadow-md);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 18px;
  cursor: pointer;
  transition: border-color 0.22s var(--ease), background-color 0.22s var(--ease),
    transform 0.22s var(--ease), box-shadow 0.22s var(--ease);
}

.dropcard:hover,
.dropcard.drag {
  border-color: var(--c-accent);
  background: rgba(255, 255, 255, 0.99);
  transform: translateY(-2px);
  box-shadow: 0 14px 36px rgba(49, 81, 216, 0.12);
}

.upload-icon {
  width: 56px;
  height: 56px;
  border-radius: 14px;
  background: linear-gradient(135deg, var(--c-accent), #4f66ea);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 6px 16px rgba(49, 81, 216, 0.24);
}

.drop-title {
  font-size: var(--fs-h2);
  font-weight: 700;
  color: var(--c-text);
  text-align: center;
}

.format-line {
  color: var(--c-text-2);
  text-align: center;
}

.import-notice-wrap {
  width: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}

.import-notice {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
  padding: 6px 14px;
  border-radius: 999px;
  background: var(--c-accent-soft);
  border: 1px solid var(--c-accent-line);
  color: var(--c-accent);
  font-weight: 600;
}

.ignored-toggle {
  height: 28px;
  padding: 0 10px;
  border-radius: 999px;
}

.ignored-panel {
  width: 100%;
  max-width: 780px;
  background: #fff;
  border: 1px solid var(--c-border);
  border-radius: 12px;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  text-align: left;
  box-shadow: var(--shadow-sm);
}

.ignored-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.ext-chip {
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid var(--c-border);
  background: var(--c-bg);
  color: var(--c-text-2);
  cursor: pointer;
}

.ext-chip.active {
  background: var(--c-accent-soft);
  border-color: var(--c-accent-line);
  color: var(--c-accent);
  font-weight: 600;
}

.ignored-search-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.ignored-search {
  flex: 1;
  height: 36px;
}

.ignored-cnt {
  color: var(--c-text-3);
  white-space: nowrap;
}

.ignored-list {
  list-style: none;
  margin: 0;
  padding: 0;
  max-height: 240px;
  overflow-y: auto;
  border: 1px solid var(--c-border);
  border-radius: 8px;
}

.ignored-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 7px 10px;
  border-bottom: 1px solid var(--c-border);
}

.ignored-item:last-child {
  border-bottom: none;
}

.ig-path {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--c-text);
}

.ig-reason {
  color: var(--c-text-3);
  white-space: nowrap;
}

.ignored-more {
  align-self: center;
}

.controls-row {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-top: 4px;
}

.recent-section {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.recent-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.doc-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(280px, 100%), 1fr));
  gap: 12px;
}

.doc-tile {
  padding: 16px 18px;
  border-radius: 12px;
  border: 1px solid var(--c-border);
  background: rgba(255, 255, 255, 0.95);
  box-shadow: var(--shadow-sm);
  display: flex;
  flex-direction: column;
  gap: 10px;
  cursor: pointer;
  transition: border-color 0.2s var(--ease), box-shadow 0.2s var(--ease), transform 0.2s var(--ease);
}

.doc-tile:hover {
  border-color: var(--c-accent-line);
  box-shadow: var(--shadow-md);
  transform: translateY(-2px);
}

.tile-top {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.tile-icon {
  color: var(--c-accent);
  flex-shrink: 0;
}

.tile-name {
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.tile-meta-line {
  color: var(--c-text-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

@media (max-width: 640px) {
  .home {
    padding: 20px 14px 36px;
  }
  .hero {
    gap: 18px;
  }
  .dropcard {
    padding: 24px 16px;
    gap: 14px;
  }
  .upload-icon {
    width: 48px;
    height: 48px;
  }
  .controls-row {
    width: 100%;
    gap: 8px;
  }
  .controls-row .btn {
    flex: 1 1 130px;
  }
  .recent-head {
    flex-wrap: wrap;
  }
  .ignored-search-row {
    flex-wrap: wrap;
  }
  .ig-reason {
    max-width: 44%;
    overflow: hidden;
    text-overflow: ellipsis;
  }
}
</style>
