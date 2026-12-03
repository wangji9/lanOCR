<template>
  <section class="viewer-pane panel">
    <div class="panel-header">
      <h2>原文对照</h2>
      <div class="toolbar-group">
        <button
          class="btn"
          :class="{ 'btn-active': store.imageKind === 'original' }"
          @click="store.imageKind = 'original'"
        >
          原图
        </button>
        <button
          class="btn"
          :class="{ 'btn-active': store.imageKind === 'preprocessed' }"
          @click="store.imageKind = 'preprocessed'"
        >
          预处理图
        </button>
        <button
          class="btn"
          :class="{ 'btn-active': store.showOverlays }"
          @click="store.showOverlays = !store.showOverlays"
        >
          区块叠加
        </button>
        <button class="btn" @click="zoomOut">－</button>
        <span class="badge">{{ Math.round(zoom * 100) }}%</span>
        <button class="btn" @click="zoomIn">＋</button>
        <button class="btn" @click="zoom = 1">100%</button>
      </div>
    </div>

    <div v-if="page && page.preprocess_ops.length > 0" class="ops-strip">
      <span class="badge badge-indigo">{{ QUALITY_ZH[page.detected_quality] || '待检测' }}</span>
      <span v-for="op in page.preprocess_ops" :key="op" class="badge">{{ op }}</span>
    </div>

    <div class="canvas-scroll">
      <div v-if="!page" class="empty-state">暂无页面</div>
      <div
        v-else
        class="image-stage"
        :style="{ width: `${Math.round(zoom * 100)}%` }"
      >
        <img
          :src="imageUrl"
          :alt="`第 ${page.page_index + 1} 页`"
          class="page-img"
        />

        <svg
          v-if="store.showOverlays && page.width > 0 && page.height > 0"
          class="overlay-svg"
          :viewBox="`0 0 ${page.width} ${page.height}`"
          preserveAspectRatio="none"
        >
          <g
            v-for="blk in page.blocks"
            :key="blk.id"
            class="overlay-block"
            @mouseenter="store.hoveredBlockId = blk.id"
            @mouseleave="store.hoveredBlockId = null"
            @click="selectBlock(blk.id)"
          >
            <polygon
              :points="polygonPoints(blk)"
              :stroke="blockColor(blk.block_label)"
              :fill="blockColor(blk.block_label)"
              :fill-opacity="isHighlighted(blk.id) ? 0.28 : 0.08"
              :stroke-width="isHighlighted(blk.id) ? Math.max(4, page.width * 0.004) : Math.max(2, page.width * 0.002)"
            />
            <rect
              :x="blk.bbox[0]"
              :y="Math.max(0, blk.bbox[1] - badgeHeight(page.height))"
              :width="badgeWidth(page.width)"
              :height="badgeHeight(page.height)"
              :fill="blockColor(blk.block_label)"
              rx="4"
            />
            <text
              :x="blk.bbox[0] + badgeWidth(page.width) * 0.5"
              :y="Math.max(badgeHeight(page.height) * 0.72, blk.bbox[1] - badgeHeight(page.height) * 0.25)"
              text-anchor="middle"
              fill="#ffffff"
              :font-size="Math.max(18, Math.round(page.height * 0.015))"
              font-weight="700"
            >
              {{ blk.block_order + 1 }}
            </text>
          </g>
        </svg>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useOcrStore } from '@/stores/ocrStore'
import { BLOCK_LABEL_COLOR, QUALITY_ZH, type BlockItem } from '@/types/ocr'

const store = useOcrStore()
const zoom = ref(1)

const page = computed(() => store.currentPage)

const imageUrl = computed(() => {
  if (!page.value) return ''
  return store.imageKind === 'preprocessed'
    ? page.value.preprocessed_image_url
    : page.value.original_image_url
})

function zoomIn() {
  zoom.value = Math.min(2.4, Number((zoom.value + 0.2).toFixed(2)))
}

function zoomOut() {
  zoom.value = Math.max(0.5, Number((zoom.value - 0.2).toFixed(2)))
}

function blockColor(label: string): string {
  return BLOCK_LABEL_COLOR[label] || '#1e3a5f'
}

function isHighlighted(id: string): boolean {
  return store.activeBlockId === id || store.hoveredBlockId === id
}

function selectBlock(id: string) {
  store.activeBlockId = id
  const el = document.getElementById(`ocr-block-${id}`)
  el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

function polygonPoints(blk: BlockItem): string {
  if (blk.polygon && blk.polygon.length >= 4) {
    return blk.polygon.map((p) => `${p[0]},${p[1]}`).join(' ')
  }
  const [x1 = 0, y1 = 0, x2 = 0, y2 = 0] = blk.bbox || []
  return `${x1},${y1} ${x2},${y1} ${x2},${y2} ${x1},${y2}`
}

function badgeWidth(pageW: number): number {
  return Math.max(36, Math.round(pageW * 0.032))
}

function badgeHeight(pageH: number): number {
  return Math.max(28, Math.round(pageH * 0.024))
}
</script>

<style scoped>
.viewer-pane {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 640px;
  overflow: hidden;
}

.toolbar-group {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.ops-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 18px;
  border-bottom: 1px solid var(--border-main);
  background: var(--bg-subtle);
  flex-wrap: wrap;
}

.canvas-scroll {
  flex: 1;
  overflow: auto;
  padding: 18px;
  background: #eae4d8;
}

.image-stage {
  position: relative;
  margin: 0 auto;
  background: #ffffff;
  box-shadow: 0 4px 18px rgba(28, 25, 23, 0.16);
}

.page-img {
  display: block;
  width: 100%;
  height: auto;
  user-select: none;
}

.overlay-svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

.overlay-block {
  cursor: pointer;
}

.empty-state {
  padding: 64px 20px;
  text-align: center;
  color: var(--ink-muted);
  font-size: 16pt;
}
</style>
