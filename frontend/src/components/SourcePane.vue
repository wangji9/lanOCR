<template>
  <section class="source-pane">
    <div class="pane-bar">
      <div class="bar-left">
        <div class="seg">
          <button
            :class="{ on: store.imageKind === 'preprocessed' }"
            @click="store.imageKind = 'preprocessed'"
          >
            预处理图
          </button>
          <button
            :class="{ on: store.imageKind === 'original' }"
            @click="store.imageKind = 'original'"
          >
            原图
          </button>
        </div>
        <span class="doc-name" :title="doc?.filename">{{ doc?.filename }}</span>
      </div>

      <div class="bar-right">
        <span v-if="page" class="chip">{{ QUALITY_ZH[page.detected_quality] || '待检测' }}</span>
        <span v-for="op in (page?.preprocess_ops || []).slice(0, 1)" :key="op" class="chip">
          {{ op }}
        </span>
      </div>
    </div>

    <div class="canvas-area">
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
        :style="{ width: `${Math.round(zoom * 100)}%` }"
      >
        <img :src="imageUrl" :alt="doc?.filename || '原图'" class="page-img" />

        <!--
          Hover-only correspondence:
          Blocks remain invisible until the pointer hovers over a region or highlights a block in the result pane.
        -->
        <div v-if="page.width > 0 && page.height > 0" class="overlay-layer">
          <div
            v-for="blk in page.blocks"
            :key="blk.id"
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

      <!-- Floating bottom control pill matching PaddleOCR -->
      <div v-if="doc && doc.pages.length" class="float-controls">
        <button
          class="icon-btn"
          :disabled="store.activePageIndex <= 0"
          @click="store.activePageIndex--"
        >
          <Icon name="chevronLeft" :size="18" />
        </button>
        <span class="page-num">{{ store.activePageIndex + 1 }} / {{ doc.pages.length }}</span>
        <button
          class="icon-btn"
          :disabled="store.activePageIndex >= doc.pages.length - 1"
          @click="store.activePageIndex++"
        >
          <Icon name="chevronRight" :size="18" />
        </button>

        <i class="divider" />

        <button class="icon-btn" title="缩小" @click="zoom = Math.max(0.5, +(zoom - 0.15).toFixed(2))">
          <Icon name="zoomOut" :size="18" />
        </button>
        <span class="zoom-num">{{ Math.round(zoom * 100) }}%</span>
        <button class="icon-btn" title="放大" @click="zoom = Math.min(2.4, +(zoom + 0.15).toFixed(2))">
          <Icon name="zoomIn" :size="18" />
        </button>
        <button class="icon-btn" title="适应宽度" @click="zoom = 1">
          <Icon name="fit" :size="18" />
        </button>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import { useOcrStore } from '@/stores/ocrStore'
import { BLOCK_LABEL_ZH, QUALITY_ZH, type BlockItem } from '@/types/ocr'

const store = useOcrStore()
const zoom = ref(1)
const copiedId = ref<string | null>(null)

const doc = computed(() => store.activeDocument)
const page = computed(() => store.currentPage)

const imageUrl = computed(() => {
  if (!page.value) return ''
  return store.imageKind === 'original'
    ? page.value.original_image_url
    : page.value.preprocessed_image_url
})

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
  const el = document.getElementById(`result-block-${id}`)
  el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

async function copyBlock(blk: BlockItem) {
  const txt = blk.edited_content ?? blk.content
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

.bar-left,
.bar-right {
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

.canvas-area {
  position: relative;
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 16px 16px 72px;
}

.empty {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-text-3);
}

.progress-card {
  width: 340px;
  padding: 20px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  border-radius: 8px;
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
  border-radius: 3px;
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
  border-radius: 4px;
  background: var(--c-panel);
  color: var(--c-text);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
  cursor: pointer;
}
.bbox-copy:hover {
  border-color: var(--c-accent);
  color: var(--c-accent);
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

.page-num,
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

@media (max-width: 760px) {
  .bar-right {
    display: none;
  }
}
</style>
