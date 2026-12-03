<template>
  <section class="translate-pane">
    <div class="pane-bar">
      <div class="bar-left">
        <span class="pane-title">中文译文</span>
        <span v-if="doc?.translation_status === 'translating'" class="chip">翻译中...</span>
      </div>
      <div class="bar-right">
        <button
          class="icon-btn"
          title="重新翻译"
          :disabled="!doc || doc.translation_status === 'translating'"
          @click="store.triggerTranslate(true)"
        >
          <Icon name="refresh" :size="19" />
        </button>
        <button class="icon-btn" :title="copied ? '已复制' : '复制本页译文'" :disabled="!page" @click="copyTranslations">
          <Icon :name="copied ? 'check' : 'copy'" :size="19" />
        </button>
      </div>
    </div>

    <div class="pane-body" :class="`paper-${store.reader.paperTheme}`" :style="sheetStyle">
      <div v-if="!page" class="empty">暂无译文</div>
      <div v-else-if="doc?.translation_status === 'translating' && !hasAnyTranslation" class="empty">
        正在调用 Paddle 翻译管线译为中文...
      </div>
      <div v-else class="trans-list">
        <div
          v-for="blk in page.blocks"
          :key="blk.id"
          class="trans-block"
          :class="{ active: isHighlighted(blk.id) }"
          @mouseenter="store.hoveredBlockId = blk.id"
          @mouseleave="store.hoveredBlockId = null"
          @click="store.focusBlock(blk.id)"
        >
          <span v-if="isHighlighted(blk.id)" class="b-tag">
            {{ BLOCK_LABEL_ZH[blk.block_label] || blk.block_label }}
          </span>
          <figure v-if="blk.image_url" class="r-figure">
            <img :src="blk.image_url" :alt="BLOCK_LABEL_ZH[blk.block_label] || '文档图像'" loading="lazy" />
          </figure>
          <div v-if="blk.block_label === 'table'" class="r-table" v-html="renderTable(zhOf(blk))" />
          <p v-else-if="zhOf(blk) || !blk.image_url" class="zh-p">{{ zhOf(blk) || '（待翻译）' }}</p>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import { useOcrStore } from '@/stores/ocrStore'
import { BLOCK_LABEL_ZH, type BlockItem } from '@/types/ocr'

const store = useOcrStore()
const copied = ref(false)

const doc = computed(() => store.activeDocument)
const page = computed(() => store.currentPage)

const hasAnyTranslation = computed(() =>
  Boolean(page.value?.blocks.some((b) => (b.translated_content || '').trim()))
)

const sheetStyle = computed(() => {
  const fontMap: Record<string, string> = {
    serif: 'var(--font-ocr-serif)',
    sans: 'var(--font-ocr-sans)',
    kai: 'var(--font-ocr-kai)',
  }
  return {
    fontFamily: fontMap[store.reader.fontPreset] || 'var(--font-ocr-serif)',
    fontSize: `${Math.max(14, store.reader.fontSizePt)}pt`,
    lineHeight: String(store.reader.lineHeight),
  }
})

function zhOf(blk: BlockItem): string {
  return (blk.translated_content || '').trim()
}

function isHighlighted(id: string): boolean {
  return store.hoveredBlockId === id || store.focusedBlockId === id
}

function esc(raw: string): string {
  return raw.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

function renderTable(raw: string): string {
  if (!raw) return ''
  if (/<table[\s>]/i.test(raw)) {
    return raw.replace(/<script[\s\S]*?<\/script>/gi, '')
  }
  return `<p>${esc(raw)}</p>`
}

async function copyTranslations() {
  if (!page.value) return
  const txt = page.value.blocks.map((b) => zhOf(b)).filter(Boolean).join('\n\n')
  await navigator.clipboard.writeText(txt)
  copied.value = true
  window.setTimeout(() => (copied.value = false), 1500)
}
</script>

<style scoped>
.translate-pane {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  height: 100%;
  background: var(--c-panel);
  border-left: 1px solid var(--c-border);
}

.pane-bar {
  height: var(--bar-h);
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 0 14px;
  background: var(--c-panel);
  border-bottom: 1px solid var(--c-border);
}

.bar-left,
.bar-right {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.pane-title {
  font-weight: 700;
  color: var(--c-accent);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.pane-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 20px clamp(14px, 2vw, 24px) 48px;
}
.paper-white {
  background: #ffffff;
}
.paper-ivory {
  background: #fbf9f4;
}
.paper-slate {
  background: #f5f7fa;
}

.empty {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-text-3);
}

.trans-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.trans-block {
  position: relative;
  padding: 10px 14px;
  border-radius: 10px;
  border: 1px solid transparent;
  cursor: pointer;
  transition: border-color 0.2s var(--ease), background-color 0.2s var(--ease);
}
.trans-block.active {
  border-color: var(--c-accent-line);
  background: rgba(49, 81, 216, 0.05);
}

.r-figure {
  margin: 4px 0 8px;
}
.r-figure img {
  display: block;
  max-width: 100%;
  height: auto;
  border-radius: 10px;
  border: 1px solid var(--c-border);
  box-shadow: var(--shadow-sm);
}

.b-tag {
  position: absolute;
  right: 8px;
  top: 6px;
  padding: 1px 8px;
  background: var(--c-accent);
  color: #fff;
  border-radius: 4px;
  line-height: 1.3;
  white-space: nowrap;
  pointer-events: none;
}

.zh-p {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}

.r-table :deep(table) {
  width: 100%;
  border-collapse: collapse;
}
.r-table :deep(th),
.r-table :deep(td) {
  border: 1px solid var(--c-border-strong);
  padding: 8px 10px;
  text-align: left;
}
</style>
