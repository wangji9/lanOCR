<template>
  <section class="source-pane">
    <div class="pane-bar">
      <div class="bar-left">
        <span class="orig-badge">文档原图</span>
        <span class="doc-name" :title="doc?.filename">{{ doc?.filename }}</span>
      </div>

      <div v-if="doc && doc.pages.length" class="bar-pager">
        <button
          type="button"
          class="icon-btn bar-flip-btn"
          :disabled="store.activePageIndex <= 0"
          title="上一页（← / PageUp）"
          @click="goPage(store.activePageIndex - 1)"
        >
          <Icon name="chevronLeft" :size="18" />
        </button>
        <button
          type="button"
          class="page-jump-btn bar-page-btn"
          title="点击快速选页或输入页码"
          @click="togglePagePicker"
        >
          {{ store.activePageIndex + 1 }} / {{ doc.pages.length }}
        </button>
        <button
          type="button"
          class="icon-btn bar-flip-btn"
          :disabled="store.activePageIndex >= doc.pages.length - 1"
          title="下一页（→ / PageDown）"
          @click="goPage(store.activePageIndex + 1)"
        >
          <Icon name="chevronRight" :size="18" />
        </button>
      </div>
    </div>

    <div class="source-body">
      <!-- Floating Left / Right Quick-Flip Side Buttons for Rapid Page Turning -->
      <button
        v-if="doc && doc.pages.length > 1 && store.activePageIndex > 0"
        type="button"
        class="side-flip-btn side-prev"
        title="上一页（←）"
        @click="goPage(store.activePageIndex - 1)"
      >
        <Icon name="chevronLeft" :size="22" />
      </button>
      <button
        v-if="doc && doc.pages.length > 1 && store.activePageIndex < doc.pages.length - 1"
        type="button"
        class="side-flip-btn side-next"
        title="下一页（→）"
        @click="goPage(store.activePageIndex + 1)"
      >
        <Icon name="chevronRight" :size="22" />
      </button>

      <div
        ref="canvasRef"
        class="canvas-area"
        @scroll="onCanvasScroll"
        @touchstart.passive="onTouchStart"
        @touchend.passive="onTouchEnd"
      >
      <div v-if="!page" class="empty">
        <template v-if="doc && (doc.status === 'processing' || doc.status === 'queued')">
          <div class="progress-card">
            <h3>{{ doc.stage }}</h3>
            <div class="progress"><i :style="{ width: `${doc.progress}%` }" /></div>
            <div class="pct">{{ Math.round(doc.progress) }}%</div>
          </div>
        </template>
        <span v-else>暂无页面</span>
      </div>

      <div
        v-else
        class="page-stage"
        :style="{ width: `${Math.round(store.workspaceZoom * 100)}%` }"
      >
        <img :src="imageUrl" :alt="doc?.filename || '原图'" class="page-img" />

        <!--
          Hover-only correspondence:
          Blocks remain invisible until pointer hovers over a region or highlights a block in OCR/Translation panes.
        -->
        <div v-if="page.width > 0 && page.height > 0" class="overlay-layer">
          <div
            v-for="blk in page.blocks"
            :key="blk.id"
            :id="`source-box-${blk.id}`"
            class="bbox-hit"
            :class="{ active: isBlockHighlighted(blk.id) }"
            :style="boxStyle(blk)"
            @mouseenter="store.hoveredBlockId = blk.id"
            @mouseleave="store.hoveredBlockId = null"
            @click="onSelectBlock(blk.id)"
          >
            <template v-if="isBlockHighlighted(blk.id)">
              <span class="bbox-tag">{{ BLOCK_LABEL_ZH[blk.block_label] || blk.block_label }}</span>
              <button
                type="button"
                class="bbox-copy"
                @click.stop="copyBlock(blk)"
              >
                <Icon :name="copiedId === blk.id ? 'check' : 'copy'" :size="16" />
                {{ copiedId === blk.id ? '已复制' : '复制' }}
              </button>
            </template>
          </div>
        </div>
      </div>

      <!-- Clickable Page Picker Popover above bottom control pill -->
      <div v-if="pagePickerOpen && doc && doc.pages.length" class="page-popover" @click.stop>
        <div class="popover-head">
          <span>选择页码（共 {{ doc.pages.length }} 页）</span>
          <form class="jump-form" @submit.prevent="jumpInputPage">
            <input
              v-model.number="jumpNum"
              type="number"
              min="1"
              :max="doc.pages.length"
              class="input jump-input"
              placeholder="页码"
            />
            <button type="submit" class="btn btn-primary jump-go">跳转</button>
          </form>
        </div>
        <div class="page-grid">
          <button
            v-for="p in doc.pages"
            :key="p.id"
            type="button"
            class="pg-cell"
            :class="{ on: p.page_index === store.activePageIndex }"
            @click="selectPage(p.page_index)"
          >
            {{ p.page_index + 1 }}
          </button>
        </div>
      </div>

      <!-- Floating bottom control pill: Page Selector + Synchronized 3-Pane Zoom -->
      <div v-if="doc && doc.pages.length" class="float-controls">
        <button
          class="icon-btn"
          :disabled="store.activePageIndex <= 0"
          title="上一页"
          @click="goPage(store.activePageIndex - 1)"
        >
          <Icon name="chevronLeft" :size="18" />
        </button>

        <button
          type="button"
          class="page-jump-btn"
          title="点击选择或输入页码"
          @click="togglePagePicker"
        >
          {{ store.activePageIndex + 1 }} / {{ doc.pages.length }}
        </button>

        <button
          class="icon-btn"
          :disabled="store.activePageIndex >= doc.pages.length - 1"
          title="下一页"
          @click="goPage(store.activePageIndex + 1)"
        >
          <Icon name="chevronRight" :size="18" />
        </button>

        <i class="divider" />

        <button
          class="icon-btn"
          title="三栏同步缩小"
          @click="stepZoom(-0.15)"
        >
          <Icon name="zoomOut" :size="18" />
        </button>
        <span class="zoom-num">{{ Math.round(store.workspaceZoom * 100) }}%</span>
        <button
          class="icon-btn"
          title="三栏同步放大"
          @click="stepZoom(0.15)"
        >
          <Icon name="zoomIn" :size="18" />
        </button>
        <button class="icon-btn" title="恢复 100% 大小" @click="store.workspaceZoom = 1">
          <Icon name="fit" :size="18" />
        </button>
      </div>
    </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import Icon from './Icon.vue'
import { useOcrStore } from '@/stores/ocrStore'
import { BLOCK_LABEL_ZH, type BlockItem } from '@/types/ocr'

const store = useOcrStore()
const canvasRef = ref<HTMLElement | null>(null)
const copiedId = ref<string | null>(null)
const pagePickerOpen = ref(false)
const jumpNum = ref<number>(1)
const preloadedUrls = new Set<string>()
let suppressScroll = false
let touchStartX = 0
let touchStartY = 0

const doc = computed(() => store.activeDocument)
const page = computed(() => store.currentPage)

const imageUrl = computed(() => {
  if (!page.value) return ''
  return page.value.original_image_url || page.value.preprocessed_image_url
})

function preloadNeighborPages(centerIdx: number) {
  const pages = doc.value?.pages
  if (!pages?.length) return
  for (const offset of [-1, 1, 2, 3]) {
    const p = pages[centerIdx + offset]
    const url = p?.original_image_url || p?.preprocessed_image_url
    if (url && !preloadedUrls.has(url)) {
      preloadedUrls.add(url)
      const img = new window.Image()
      img.decoding = 'async'
      img.src = url
    }
  }
}

watch(
  () => [store.activePageIndex, doc.value?.id] as const,
  ([idx]) => {
    jumpNum.value = idx + 1
    preloadNeighborPages(idx)
  },
  { immediate: true }
)

function onKeyDown(ev: KeyboardEvent) {
  if (store.view !== 'workspace' || !doc.value?.pages?.length) return
  const target = ev.target as HTMLElement | null
  if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT' || target.isContentEditable)) {
    return
  }
  if (ev.key === 'ArrowLeft' || ev.key === 'PageUp') {
    if (store.activePageIndex > 0) {
      ev.preventDefault()
      goPage(store.activePageIndex - 1)
    }
  } else if (ev.key === 'ArrowRight' || ev.key === 'PageDown') {
    if (store.activePageIndex < doc.value.pages.length - 1) {
      ev.preventDefault()
      goPage(store.activePageIndex + 1)
    }
  }
}

function onTouchStart(ev: TouchEvent) {
  if (ev.touches.length !== 1) return
  touchStartX = ev.touches[0].clientX
  touchStartY = ev.touches[0].clientY
}

function onTouchEnd(ev: TouchEvent) {
  if (!doc.value?.pages?.length || store.workspaceZoom > 1.05 || ev.changedTouches.length !== 1) return
  const dx = ev.changedTouches[0].clientX - touchStartX
  const dy = ev.changedTouches[0].clientY - touchStartY
  if (Math.abs(dx) >= 64 && Math.abs(dy) <= 44) {
    if (dx < 0) {
      goPage(store.activePageIndex + 1)
    } else {
      goPage(store.activePageIndex - 1)
    }
  }
}

onMounted(() => {
  window.addEventListener('keydown', onKeyDown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeyDown)
})

watch(
  () => store.scrollSyncState.seq,
  () => {
    const st = store.scrollSyncState
    if (!st.origin || st.origin === 'source' || !canvasRef.value) return
    const el = canvasRef.value
    const max = Math.max(1, el.scrollHeight - el.clientHeight)
    suppressScroll = true
    el.scrollTop = st.ratio * max
    window.requestAnimationFrame(() => {
      suppressScroll = false
    })
  }
)

function onCanvasScroll() {
  if (suppressScroll || !canvasRef.value) return
  const el = canvasRef.value
  const max = el.scrollHeight - el.clientHeight
  if (max > 10) {
    store.emitScrollSync('source', el.scrollTop / max)
  }
}

function isBlockHighlighted(id: string): boolean {
  return store.hoveredBlockId === id || store.focusedBlockId === id
}

function boxStyle(blk: BlockItem) {
  if (!page.value || !page.value.width || !page.value.height) return {}
  const [x1 = 0, y1 = 0, x2 = 0, y2 = 0] = blk.bbox || []
  const left = (x1 / page.value.width) * 100
  const top = (y1 / page.value.height) * 100
  const width = Math.max(2, ((x2 - x1) / page.value.width) * 100)
  const height = Math.max(1.5, ((y2 - y1) / page.value.height) * 100)
  return {
    left: `${left.toFixed(3)}%`,
    top: `${top.toFixed(3)}%`,
    width: `${width.toFixed(3)}%`,
    height: `${height.toFixed(3)}%`,
  }
}

function onSelectBlock(id: string) {
  store.focusBlock(id, 'source')
}

function togglePagePicker() {
  pagePickerOpen.value = !pagePickerOpen.value
  jumpNum.value = store.activePageIndex + 1
}

function goPage(idx: number) {
  if (!doc.value) return
  const nextIdx = Math.max(0, Math.min(doc.value.pages.length - 1, idx))
  store.activePageIndex = nextIdx
  pagePickerOpen.value = false
  if (canvasRef.value) {
    canvasRef.value.scrollTop = 0
  }
}

function selectPage(idx: number) {
  goPage(idx)
}

function jumpInputPage() {
  if (!doc.value) return
  const target = Math.max(1, Math.min(doc.value.pages.length, Number(jumpNum.value) || 1))
  goPage(target - 1)
}

function stepZoom(delta: number) {
  store.workspaceZoom = Math.max(0.65, Math.min(2.0, +(store.workspaceZoom + delta).toFixed(2)))
}

async function copyBlock(blk: BlockItem) {
  const txt = blk.edited_content ?? blk.content
  if (!txt) return
  await navigator.clipboard.writeText(txt)
  copiedId.value = blk.id
  window.setTimeout(() => {
    if (copiedId.value === blk.id) copiedId.value = null
  }, 1500)
}
</script>

<style scoped>
.source-pane {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  height: 100%;
  background: var(--c-canvas);
  border-right: 1px solid var(--c-border);
}

.pane-bar {
  height: var(--bar-h);
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 0 14px;
  background: var(--c-panel);
  border-bottom: 1px solid var(--c-border);
}

.bar-left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.doc-name {
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.orig-badge {
  flex-shrink: 0;
  padding: 3px 10px;
  border-radius: 7px;
  background: var(--c-accent-soft);
  color: var(--c-accent);
  font-size: 13px;
  font-weight: 700;
  white-space: nowrap;
}

.bar-pager {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}

.bar-flip-btn {
  width: 30px;
  height: 30px;
}

.bar-page-btn {
  height: 30px;
  padding: 0 9px;
  font-size: 13px;
}

.source-body {
  position: relative;
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.side-flip-btn {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  z-index: 12;
  width: 38px;
  height: 52px;
  border: 1px solid var(--c-border-strong);
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.88);
  backdrop-filter: blur(6px);
  color: var(--c-text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.12);
  opacity: 0.72;
  transition: opacity 0.18s var(--ease), background-color 0.18s var(--ease), color 0.18s var(--ease),
    transform 0.18s var(--ease);
}

.side-flip-btn:hover {
  opacity: 1;
  background: var(--c-panel);
  color: var(--c-accent);
  border-color: var(--c-accent-line);
  transform: translateY(-50%) scale(1.04);
}

.side-prev {
  left: 10px;
}

.side-next {
  right: 14px;
}

.canvas-area {
  position: relative;
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 16px 16px 76px;
}

.empty {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-text-3);
}

.progress-card {
  width: min(340px, 100%);
  padding: 20px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  border-radius: 10px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  text-align: center;
}
.pct {
  font-weight: 700;
  color: var(--c-accent);
}

.page-stage {
  position: relative;
  margin: 0 auto;
  background: #fff;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.08);
}

.page-img {
  display: block;
  width: 100%;
  height: auto;
  user-select: none;
}

.overlay-layer {
  position: absolute;
  inset: 0;
}

.bbox-hit {
  position: absolute;
  border: 1.5px solid transparent;
  background: transparent;
  cursor: pointer;
  transition: background-color 0.12s, border-color 0.12s;
}

.bbox-hit.active {
  border-color: var(--c-accent);
  background: rgba(52, 86, 209, 0.14);
  z-index: 5;
}

.bbox-tag {
  position: absolute;
  left: -1px;
  bottom: 100%;
  margin-bottom: 2px;
  padding: 2px 8px;
  background: var(--c-accent);
  color: #fff;
  border-radius: 4px;
  white-space: nowrap;
  line-height: 1.3;
  pointer-events: none;
}

.bbox-copy {
  position: absolute;
  right: 6px;
  bottom: 6px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 10px;
  border: 1px solid var(--c-border-strong);
  border-radius: 6px;
  background: var(--c-panel);
  color: var(--c-text);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
  cursor: pointer;
}
.bbox-copy:hover {
  border-color: var(--c-accent);
  color: var(--c-accent);
}

.page-popover {
  position: sticky;
  bottom: 64px;
  margin: 0 auto 8px;
  width: min(360px, calc(100% - 20px));
  padding: 12px;
  background: var(--c-panel);
  border: 1px solid var(--c-border-strong);
  border-radius: 12px;
  box-shadow: 0 12px 32px rgba(15, 23, 42, 0.18);
  z-index: 15;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.popover-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.jump-form {
  display: flex;
  gap: 6px;
  align-items: center;
}
.jump-input {
  width: 74px;
  height: 32px;
  padding: 0 8px;
}
.jump-go {
  height: 32px;
  padding: 0 10px;
}
.page-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(42px, 1fr));
  gap: 6px;
  max-height: 190px;
  overflow-y: auto;
}
.pg-cell {
  height: 32px;
  border-radius: 6px;
  border: 1px solid var(--c-border);
  background: var(--c-bg);
  cursor: pointer;
}
.pg-cell:hover {
  border-color: var(--c-accent);
}
.pg-cell.on {
  background: var(--c-accent);
  border-color: var(--c-accent);
  color: #fff;
  font-weight: 700;
}

.float-controls {
  position: sticky;
  bottom: 12px;
  margin: 12px auto 0;
  width: fit-content;
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.1);
  z-index: 10;
}

.page-jump-btn {
  height: 32px;
  padding: 0 10px;
  border: none;
  border-radius: 999px;
  background: var(--c-hover);
  color: var(--c-accent);
  font-weight: 700;
  cursor: pointer;
  white-space: nowrap;
}
.page-jump-btn:hover {
  background: var(--c-accent-soft);
}

.zoom-num {
  padding: 0 6px;
  white-space: nowrap;
}

.divider {
  width: 1px;
  height: 18px;
  background: var(--c-border);
  margin: 0 4px;
}

@media (max-width: 960px) {
  .source-pane {
    border-right: none;
  }
}

@media (max-width: 600px) {
  .pane-bar {
    padding: 0 8px;
    gap: 6px;
  }
  .bar-left {
    gap: 6px;
  }
  .canvas-area {
    padding: 10px 8px 72px;
  }
  .float-controls {
    max-width: calc(100% - 12px);
    padding: 3px 6px;
    gap: 2px;
  }
  .float-controls .icon-btn {
    width: 30px;
    height: 30px;
  }
  .page-jump-btn {
    height: 28px;
    padding: 0 8px;
  }
  .zoom-num {
    padding: 0 4px;
  }
  .divider {
    margin: 0 2px;
  }
  .side-flip-btn {
    width: 32px;
    height: 44px;
    opacity: 0.82;
  }
  .side-prev {
    left: 6px;
  }
  .side-next {
    right: 6px;
  }
}
</style>
