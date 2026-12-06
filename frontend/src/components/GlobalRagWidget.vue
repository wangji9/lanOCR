<template>
  <!-- Draggable Floating Launcher Button -->
  <button
    v-if="!store.ragOpen"
    class="rag-fab"
    :style="fabPosStyle"
    title="点击打开或拖拽移动全局 RAG 智能问答悬浮窗"
    @mousedown="onFabMouseDown"
  >
    <Icon name="sparkles" :size="20" />
    <span>智能库问答</span>
  </button>

  <!-- Freely Draggable & Resizable Floating Global RAG Panel -->
  <section
    v-else
    class="rag-float"
    :style="{
      left: `${posX}px`,
      top: `${posY}px`,
      width: `${panelW}px`,
      height: `${panelH}px`,
    }"
  >
    <!-- 8-Direction Free Edge & Corner Resize Handles -->
    <div
      v-for="h in resizeHandles"
      :key="h.dir"
      :class="['resize-handle', `resize-${h.dir}`]"
      title="拖动边框或四角自定义窗口大小"
      @mousedown.prevent.stop="startResize(h.dir, $event)"
    />

    <header class="rag-head" :class="{ dragging: isDragging }" @mousedown.prevent="startDragPanel">
      <div class="head-left">
        <Icon name="sparkles" :size="19" class="head-ico" />
        <h3>全局 RAG 图书馆问答</h3>
      </div>
      <div class="head-actions" @mousedown.stop>
        <button class="icon-btn" :title="expanded ? '恢复标准大小' : '放大窗口'" @click="toggleExpand">
          <Icon :name="expanded ? 'shrink' : 'expand'" :size="17" />
        </button>
        <button class="icon-btn" title="收起" @click="store.ragOpen = false">
          <Icon name="close" :size="18" />
        </button>
      </div>
    </header>

    <!-- ccswitch Model Selector & Document Scope Controls -->
    <div class="rag-controls">
      <div class="ctrl-row">
        <select
          class="select ctrl-select"
          :value="activeProfileId"
          aria-label="选择模型"
          @change="onSelectProfile"
        >
          <option value="local">本地 · {{ store.systemStatus?.llm_model || 'qwen3:4b' }}</option>
          <option v-for="p in store.aiProfiles" :key="p.id" :value="p.id">
            {{ p.name }}（{{ p.model_name }}）
          </option>
        </select>
        <button class="btn ctrl-btn" title="新增或诊断 API" @click="openApiSettings">
          API 设置
        </button>
      </div>

      <div class="scope-row">
        <div class="seg">
          <button
            :class="{ on: store.ragScopeMode === 'all' }"
            @click="store.ragScopeMode = 'all'"
          >
            全部库文档
          </button>
          <button
            v-if="store.activeDocument"
            :class="{ on: store.ragScopeMode === 'current' }"
            @click="store.ragScopeMode = 'current'"
          >
            当前文档
          </button>
          <button
            :class="{ on: store.ragScopeMode === 'selected' }"
            @click="openDocPicker"
          >
            自选多篇（{{ store.ragSelectedDocIds.length }}）
          </button>
        </div>

        <button
          v-if="store.ragScopeMode === 'selected'"
          class="btn ctrl-btn"
          @click="pickerOpen = !pickerOpen"
        >
          {{ pickerOpen ? '完成选择' : '勾选文档' }}
        </button>
      </div>

      <!-- Multi-document RAG Checklist Picker -->
      <div v-if="store.ragScopeMode === 'selected' && pickerOpen" class="doc-picker">
        <div class="picker-bar">
          <button class="btn picker-mini" @click="selectAllCompleted">全选</button>
          <button class="btn picker-mini" @click="store.ragSelectedDocIds = []">清空</button>
        </div>
        <div class="picker-list">
          <label
            v-for="d in store.documents.filter((x) => x.status === 'completed')"
            :key="d.id"
            class="picker-item"
          >
            <input
              type="checkbox"
              :checked="store.ragSelectedDocIds.includes(d.id)"
              @change="toggleRagDoc(d.id)"
            />
            <span class="picker-name">{{ d.filename }}</span>
          </label>
        </div>
      </div>
    </div>

    <!-- Streaming Messages & Source Evidence -->
    <div ref="msgListRef" class="rag-msgs">
      <div v-if="!store.ragMessages.length" class="rag-empty">
        <h3>跨文档检索增强问答（RAG）</h3>
        <div class="starter-list">
          <button class="btn" @click="askQuick('请对比并总结所选文档的核心主题与共同点。')">
            对比总结核心主题
          </button>
          <button class="btn" @click="askQuick('所选文档中涉及了哪些关键人物、地点与重要事件？')">
            检索人物与事件依据
          </button>
        </div>
      </div>

      <div
        v-for="m in store.ragMessages"
        :key="m.id"
        class="rag-msg"
        :class="m.role"
      >
        <div class="rag-bubble">
          <template v-if="m.content">{{ m.content }}</template>
          <span v-else class="wait-txt">正在跨文档检索依据并生成回答...</span>
          <span v-if="store.ragSending && store.streamingRagId === m.id" class="stream-cursor" />
        </div>

        <div v-if="m.citations?.length" class="cite-list">
          <button
            v-for="(c, idx) in m.citations"
            :key="c.document_id + c.block_id + idx"
            class="cite-pill"
            :title="c.excerpt"
            @click="jumpToSource(c.document_id, c.page_index, c.block_id)"
          >
            {{ c.filename }} · 第 {{ c.page_number }} 页
          </button>
        </div>
      </div>
    </div>

    <form class="rag-input-bar" @submit.prevent="submitRag">
      <input
        v-model="inputText"
        class="input rag-input"
        placeholder="针对个人图书馆内容提问，返回检索依据..."
        :disabled="store.ragSending"
      />
      <button type="submit" class="btn btn-primary" :disabled="store.ragSending || !inputText.trim()">
        <Icon name="send" :size="17" />
        发送
      </button>
      <button v-if="store.ragMessages.length" type="button" class="btn" @click="store.clearGlobalRag()">
        清空
      </button>
    </form>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import Icon from './Icon.vue'
import { useOcrStore } from '@/stores/ocrStore'

const store = useOcrStore()
const panelW = ref(470)
const panelH = ref(600)
const posX = ref(typeof window !== 'undefined' ? Math.max(16, window.innerWidth - 494) : 400)
const posY = ref(typeof window !== 'undefined' ? Math.max(16, window.innerHeight - 624) : 100)
const fabX = ref<number | null>(null)
const fabY = ref<number | null>(null)
const isDragging = ref(false)
const pickerOpen = ref(false)
const inputText = ref('')
const msgListRef = ref<HTMLElement | null>(null)

const activeProfileId = computed(() => store.systemStatus?.active_ai_profile_id || 'local')
const expanded = computed(() => panelW.value >= 720)
const fabPosStyle = computed(() => {
  if (fabX.value !== null && fabY.value !== null) {
    return { left: `${fabX.value}px`, top: `${fabY.value}px`, right: 'auto', bottom: 'auto' }
  }
  return {}
})

function clampPanelPos() {
  const maxX = Math.max(12, window.innerWidth - Math.min(panelW.value, window.innerWidth - 24))
  const maxY = Math.max(12, window.innerHeight - Math.min(panelH.value, window.innerHeight - 24))
  posX.value = Math.max(12, Math.min(maxX, posX.value))
  posY.value = Math.max(12, Math.min(maxY, posY.value))
}

onMounted(() => {
  clampPanelPos()
  window.addEventListener('resize', clampPanelPos)
})
onUnmounted(() => {
  window.removeEventListener('resize', clampPanelPos)
})

watch(
  () => {
    const msgs = store.ragMessages
    const last = msgs[msgs.length - 1]
    return `${msgs.length}:${last ? last.content.length : 0}:${store.ragOpen}`
  },
  async () => {
    await nextTick()
    if (msgListRef.value) {
      msgListRef.value.scrollTop = msgListRef.value.scrollHeight
    }
  }
)

function toggleExpand() {
  if (expanded.value) {
    panelW.value = 470
    panelH.value = 600
  } else {
    panelW.value = Math.min(860, window.innerWidth - 40)
    panelH.value = Math.min(760, window.innerHeight - 80)
  }
  clampPanelPos()
}

function onFabMouseDown(ev: MouseEvent) {
  const el = ev.currentTarget as HTMLElement
  const rect = el.getBoundingClientRect()
  const startX = ev.clientX
  const startY = ev.clientY
  const origLeft = rect.left
  const origTop = rect.top
  let moved = false

  const onMove = (me: MouseEvent) => {
    const dx = me.clientX - startX
    const dy = me.clientY - startY
    if (Math.abs(dx) > 4 || Math.abs(dy) > 4) moved = true
    if (moved) {
      fabX.value = Math.max(8, Math.min(window.innerWidth - rect.width - 8, origLeft + dx))
      fabY.value = Math.max(8, Math.min(window.innerHeight - rect.height - 8, origTop + dy))
    }
  }
  const onUp = () => {
    window.removeEventListener('mousemove', onMove)
    window.removeEventListener('mouseup', onUp)
    if (!moved) {
      store.ragOpen = true
      clampPanelPos()
    }
  }
  window.addEventListener('mousemove', onMove)
  window.addEventListener('mouseup', onUp)
}

function startDragPanel(ev: MouseEvent) {
  const startX = ev.clientX
  const startY = ev.clientY
  const origX = posX.value
  const origY = posY.value
  isDragging.value = true

  const onMove = (me: MouseEvent) => {
    const dx = me.clientX - startX
    const dy = me.clientY - startY
    posX.value = Math.max(8, Math.min(window.innerWidth - 120, origX + dx))
    posY.value = Math.max(8, Math.min(window.innerHeight - 60, origY + dy))
  }
  const onUp = () => {
    isDragging.value = false
    window.removeEventListener('mousemove', onMove)
    window.removeEventListener('mouseup', onUp)
  }
  window.addEventListener('mousemove', onMove)
  window.addEventListener('mouseup', onUp)
}

type ResizeDir = 'n' | 's' | 'e' | 'w' | 'ne' | 'nw' | 'se' | 'sw'

const resizeHandles: Array<{ dir: ResizeDir }> = [
  { dir: 'n' },
  { dir: 's' },
  { dir: 'e' },
  { dir: 'w' },
  { dir: 'nw' },
  { dir: 'ne' },
  { dir: 'sw' },
  { dir: 'se' },
]

function clampNum(v: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, v))
}

function startResize(dir: ResizeDir, ev: MouseEvent) {
  const startX = ev.clientX
  const startY = ev.clientY
  const origLeft = posX.value
  const origTop = posY.value
  const origW = panelW.value
  const origH = panelH.value
  const origRight = origLeft + origW
  const origBottom = origTop + origH
  const MIN_W = 360
  const MIN_H = 380

  const prevSelect = document.body.style.userSelect
  document.body.style.userSelect = 'none'

  const onMove = (me: MouseEvent) => {
    const dx = me.clientX - startX
    const dy = me.clientY - startY

    if (dir.includes('e')) {
      panelW.value = clampNum(origW + dx, MIN_W, window.innerWidth - origLeft - 8)
    } else if (dir.includes('w')) {
      const nextLeft = clampNum(origLeft + dx, 8, origRight - MIN_W)
      posX.value = nextLeft
      panelW.value = origRight - nextLeft
    }

    if (dir.includes('s')) {
      panelH.value = clampNum(origH + dy, MIN_H, window.innerHeight - origTop - 8)
    } else if (dir.includes('n')) {
      const nextTop = clampNum(origTop + dy, 8, origBottom - MIN_H)
      posY.value = nextTop
      panelH.value = origBottom - nextTop
    }
  }
  const onUp = () => {
    document.body.style.userSelect = prevSelect
    window.removeEventListener('mousemove', onMove)
    window.removeEventListener('mouseup', onUp)
  }
  window.addEventListener('mousemove', onMove)
  window.addEventListener('mouseup', onUp)
}

function openApiSettings() {
  store.ragOpen = false
  store.openSettings()
}

async function onSelectProfile(ev: Event) {
  const pid = (ev.target as HTMLSelectElement).value
  await store.activateAiProfile(pid)
}

function openDocPicker() {
  store.ragScopeMode = 'selected'
  if (!store.ragSelectedDocIds.length) {
    store.ragSelectedDocIds = store.documents.filter((d) => d.status === 'completed').slice(0, 3).map((d) => d.id)
  }
  pickerOpen.value = true
}

function selectAllCompleted() {
  store.ragSelectedDocIds = store.documents.filter((d) => d.status === 'completed').map((d) => d.id)
}

function toggleRagDoc(id: string) {
  store.ragSelectedDocIds = store.ragSelectedDocIds.includes(id)
    ? store.ragSelectedDocIds.filter((x) => x !== id)
    : [...store.ragSelectedDocIds, id]
}

async function askQuick(q: string) {
  await store.sendGlobalRag(q)
}

async function submitRag() {
  const q = inputText.value.trim()
  if (!q) return
  inputText.value = ''
  pickerOpen.value = false
  await store.sendGlobalRag(q)
}

function jumpToSource(docId: string, pageIndex: number, blockId: string) {
  store.openDocument(docId, pageIndex, blockId)
}
</script>

<style scoped>
.rag-fab {
  position: fixed;
  right: 24px;
  bottom: 24px;
  z-index: 80;
  height: 48px;
  padding: 0 20px;
  border: none;
  border-radius: 999px;
  background: linear-gradient(135deg, #2541b8, #4b63eb);
  color: #fff;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  box-shadow: 0 10px 28px rgba(49, 81, 216, 0.36);
  transition: transform 0.2s var(--ease), box-shadow 0.2s var(--ease);
}
.rag-fab:hover {
  transform: translateY(-2px);
  box-shadow: 0 14px 34px rgba(49, 81, 216, 0.45);
}

.rag-float {
  position: fixed;
  z-index: 85;
  background: var(--c-panel);
  border: 1px solid var(--c-border-strong);
  border-radius: 16px;
  box-shadow: 0 18px 50px rgba(17, 24, 39, 0.22);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.resize-handle {
  position: absolute;
  z-index: 8;
}
.resize-n {
  top: 0;
  left: 12px;
  right: 12px;
  height: 7px;
  cursor: ns-resize;
}
.resize-s {
  bottom: 0;
  left: 12px;
  right: 12px;
  height: 7px;
  cursor: ns-resize;
}
.resize-e {
  top: 12px;
  bottom: 12px;
  right: 0;
  width: 7px;
  cursor: ew-resize;
}
.resize-w {
  top: 12px;
  bottom: 12px;
  left: 0;
  width: 7px;
  cursor: ew-resize;
}
.resize-nw {
  top: 0;
  left: 0;
  width: 14px;
  height: 14px;
  cursor: nwse-resize;
  z-index: 9;
}
.resize-ne {
  top: 0;
  right: 0;
  width: 14px;
  height: 14px;
  cursor: nesw-resize;
  z-index: 9;
}
.resize-sw {
  bottom: 0;
  left: 0;
  width: 14px;
  height: 14px;
  cursor: nesw-resize;
  z-index: 9;
}
.resize-se {
  right: 0;
  bottom: 0;
  width: 18px;
  height: 18px;
  cursor: nwse-resize;
  z-index: 9;
  background: linear-gradient(315deg, rgba(49, 81, 216, 0.35) 0 42%, transparent 45%);
  border-bottom-right-radius: 16px;
}

.rag-head {
  padding: 12px 14px 12px 18px;
  background: #f8faff;
  border-bottom: 1px solid var(--c-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: grab;
  user-select: none;
}
.rag-head.dragging {
  cursor: grabbing;
}
.head-left {
  display: flex;
  align-items: center;
  gap: 8px;
}
.head-ico {
  color: var(--c-accent);
}
.head-actions {
  display: flex;
  align-items: center;
  gap: 2px;
}

.rag-controls {
  padding: 10px 14px;
  border-bottom: 1px solid var(--c-border);
  background: var(--c-panel);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.ctrl-row,
.scope-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.ctrl-select {
  flex: 1;
  min-width: 0;
  height: 40px;
  line-height: 38px;
  padding: 0 28px 0 12px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.ctrl-btn {
  height: 36px;
  padding: 0 12px;
  box-shadow: none;
}

.doc-picker {
  padding: 10px;
  border-radius: 10px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.picker-bar {
  display: flex;
  gap: 8px;
}
.picker-mini {
  height: 30px;
  padding: 0 10px;
}
.picker-list {
  max-height: 140px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.picker-item {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}
.picker-item input {
  width: 17px;
  height: 17px;
}
.picker-name {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.rag-msgs {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.rag-empty {
  padding: 28px 10px;
  text-align: center;
  display: flex;
  flex-direction: column;
  gap: 14px;
  align-items: center;
}
.starter-list {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
}

.rag-msg {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.rag-msg.user {
  align-items: flex-end;
}
.rag-msg.assistant {
  align-items: flex-start;
}
.rag-bubble {
  max-width: 92%;
  padding: 11px 14px;
  border-radius: 12px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  white-space: pre-wrap;
  word-break: break-word;
}
.rag-msg.user .rag-bubble {
  background: var(--c-accent);
  border-color: var(--c-accent);
  color: #fff;
}
.wait-txt {
  color: var(--c-text-3);
}
.stream-cursor {
  display: inline-block;
  width: 2px;
  height: 1.05em;
  margin-left: 3px;
  vertical-align: text-bottom;
  background: var(--c-accent);
  animation: blinkRag 0.9s steps(2, start) infinite;
}
@keyframes blinkRag {
  0%, 49% { opacity: 1; }
  50%, 100% { opacity: 0; }
}

.cite-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.cite-pill {
  padding: 3px 10px;
  border-radius: 999px;
  border: 1px solid var(--c-accent-line);
  background: var(--c-accent-soft);
  color: var(--c-accent);
  cursor: pointer;
}
.cite-pill:hover {
  background: var(--c-accent);
  color: #fff;
}

.rag-input-bar {
  padding: 10px 14px;
  border-top: 1px solid var(--c-border);
  background: var(--c-panel);
  display: flex;
  gap: 8px;
}
.rag-input {
  flex: 1;
  min-width: 0;
}

@media (max-width: 768px) {
  .rag-fab {
    display: none;
  }
  .rag-float {
    left: 0 !important;
    top: var(--header-h) !important;
    width: 100% !important;
    height: calc(100dvh - var(--header-h)) !important;
    border-radius: 0;
    border-left: none;
    border-right: none;
    border-bottom: none;
  }
  .resize-handle {
    display: none;
  }
  .rag-head {
    cursor: default;
    padding: 10px 12px;
  }
  .rag-controls {
    padding: 10px 12px;
  }
  .ctrl-select {
    flex: 1 1 100%;
  }
  .rag-msgs {
    padding: 12px;
  }
  .rag-input-bar {
    padding: 10px 12px calc(10px + env(safe-area-inset-bottom));
  }
}
</style>
