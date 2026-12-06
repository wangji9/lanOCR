<template>
  <section class="translate-pane">
    <div class="pane-bar">
      <div class="bar-left">
        <span class="pane-title">中文译文</span>
        <span v-if="doc?.translation_status === 'translating'" class="trans-prog-txt">
          {{ doc.translated_pages || 0 }}/{{ doc.page_count || '?' }} 页 · {{ Math.round(doc.translation_progress || 0) }}%
        </span>
      </div>
      <div class="bar-right">
        <button
          class="btn export-zh-btn"
          title="导出译文或双语对照文档"
          :disabled="!doc || doc.status !== 'completed'"
          @click="doc && store.openExport([doc.id], ['translation'])"
        >
          <Icon name="download" :size="16" />
          导出译文
        </button>
        <button
          class="icon-btn"
          title="使用当前模型重新翻译"
          :disabled="!doc || doc.translation_status === 'translating'"
          @click="store.triggerTranslate(true)"
        >
          <Icon name="refresh" :size="18" />
        </button>
        <button class="icon-btn" :title="copied ? '已复制' : '复制本页译文'" :disabled="!page" @click="copyTranslations">
          <Icon :name="copied ? 'check' : 'copy'" :size="18" />
        </button>
      </div>
    </div>

    <div
      ref="paneBodyRef"
      class="pane-body"
      :class="`paper-${store.reader.paperTheme}`"
      :style="sheetStyle"
      @scroll="onBodyScroll"
    >
      <div v-if="!page" class="empty">暂无译文</div>

      <!-- Translation Progress Card when current page isn't translated yet -->
      <div v-else-if="doc?.translation_status === 'translating' && !hasAnyTranslation" class="empty">
        <div class="trans-progress-card">
          <h3>正在使用 {{ activeModelLabel }} 译为中文</h3>
          <div class="progress"><i :style="{ width: `${Math.max(4, doc.translation_progress || 0)}%` }" /></div>
          <div class="pct">
            已完成 {{ doc.translated_pages || 0 }} / {{ doc.page_count || '?' }} 页（{{ Math.round(doc.translation_progress || 0) }}%）
          </div>
        </div>
      </div>

      <div v-else class="trans-list">
        <!-- Inline Live Progress Strip if current page translated while remaining pages continue -->
        <div v-if="doc?.translation_status === 'translating'" class="live-trans-bar">
          <div class="live-head">
            <span>{{ activeModelLabel }} 后台同步翻译中：{{ doc.translated_pages || 0 }} / {{ doc.page_count || '?' }} 页</span>
            <strong>{{ Math.round(doc.translation_progress || 0) }}%</strong>
          </div>
          <div class="progress"><i :style="{ width: `${Math.max(4, doc.translation_progress || 0)}%` }" /></div>
        </div>

        <div
          v-for="blk in page.blocks"
          :key="blk.id"
          :id="`trans-block-${blk.id}`"
          class="trans-block"
          :class="{ active: isHighlighted(blk.id) }"
          @mouseenter="store.hoveredBlockId = blk.id"
          @mouseleave="store.hoveredBlockId = null"
          @click="store.focusBlock(blk.id, 'translate')"
        >
          <span v-if="isHighlighted(blk.id)" class="b-tag">
            {{ BLOCK_LABEL_ZH[blk.block_label] || blk.block_label }}
          </span>
          <figure v-if="blk.image_url" class="r-figure" :style="figStyle">
            <img :src="blk.image_url" :alt="BLOCK_LABEL_ZH[blk.block_label] || '文档图像'" loading="lazy" />
          </figure>
          <div v-if="blk.block_label === 'table'" class="r-table" v-html="renderTable(zhOf(blk))" />
          <h1 v-else-if="blk.block_label === 'doc_title'" class="zh-h1">{{ zhOf(blk) || '（待翻译）' }}</h1>
          <h2 v-else-if="blk.block_label === 'section_title'" class="zh-h2">{{ zhOf(blk) || '（待翻译）' }}</h2>
          <p v-else-if="zhOf(blk) || !blk.image_url" class="zh-p">{{ zhOf(blk) || '（待翻译）' }}</p>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import Icon from './Icon.vue'
import { useOcrStore } from '@/stores/ocrStore'
import { BLOCK_LABEL_ZH, type BlockItem } from '@/types/ocr'

const store = useOcrStore()
const paneBodyRef = ref<HTMLElement | null>(null)
const copied = ref(false)
let suppressScroll = false

const doc = computed(() => store.activeDocument)
const page = computed(() => store.currentPage)

const activeModelLabel = computed(() => {
  if (store.systemStatus?.active_ai_profile_id === 'local') {
    return store.systemStatus?.translate_model || 'HY-MT1.5-7B'
  }
  return store.systemStatus?.active_ai_label || '外部翻译模型'
})

const hasAnyTranslation = computed(() =>
  Boolean(page.value?.blocks.some((b) => (b.translated_content || '').trim()))
)

const sheetStyle = computed(() => {
  const fontMap: Record<string, string> = {
    serif: 'var(--font-ocr-serif)',
    sans: 'var(--font-ocr-sans)',
    kai: 'var(--font-ocr-kai)',
  }
  const scaledPt = Math.max(12, +(store.reader.fontSizePt * store.workspaceZoom).toFixed(1))
  return {
    fontFamily: fontMap[store.reader.fontPreset] || 'var(--font-ocr-serif)',
    fontSize: `${scaledPt}pt`,
    lineHeight: String(store.reader.lineHeight),
  }
})

const figStyle = computed(() => ({
  maxWidth: `${Math.round(520 * store.workspaceZoom)}px`,
}))

watch(
  () => store.scrollSyncState.seq,
  () => {
    const st = store.scrollSyncState
    if (!st.origin || st.origin === 'translate' || !paneBodyRef.value) return
    const el = paneBodyRef.value
    const max = Math.max(1, el.scrollHeight - el.clientHeight)
    suppressScroll = true
    el.scrollTop = st.ratio * max
    window.requestAnimationFrame(() => {
      suppressScroll = false
    })
  }
)

function onBodyScroll() {
  if (suppressScroll || !paneBodyRef.value) return
  const el = paneBodyRef.value
  const max = el.scrollHeight - el.clientHeight
  if (max > 10) {
    store.emitScrollSync('translate', el.scrollTop / max)
  }
}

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
  padding: 0 12px;
  background: var(--c-panel);
  border-bottom: 1px solid var(--c-border);
}

.bar-left,
.bar-right {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.pane-title {
  font-weight: 700;
  color: var(--c-accent);
  white-space: nowrap;
}

.trans-prog-txt {
  color: var(--c-accent);
  white-space: nowrap;
}

.export-zh-btn {
  height: 34px;
  padding: 0 12px;
  box-shadow: none;
}

.pane-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 18px clamp(14px, 1.8vw, 22px) 48px;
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

.trans-progress-card {
  width: min(380px, 100%);
  padding: 22px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  text-align: center;
  color: var(--c-text);
}
.pct {
  color: var(--c-accent);
  font-weight: 700;
}

.live-trans-bar {
  padding: 10px 14px;
  border-radius: 10px;
  background: var(--c-accent-soft);
  border: 1px solid var(--c-accent-line);
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.live-head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  color: var(--c-accent);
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
  z-index: 4;
  pointer-events: none;
}

.zh-h1 {
  font-size: 1.45em;
  line-height: 1.35;
}
.zh-h2 {
  font-size: 1.2em;
  line-height: 1.4;
}
.zh-p {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}

.r-table {
  overflow-x: auto;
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

@media (max-width: 960px) {
  .translate-pane {
    border-left: none;
  }
}

@media (max-width: 600px) {
  .pane-bar {
    padding: 0 10px;
    gap: 6px;
  }
  .pane-body {
    padding: 12px 12px 28px;
  }
  .export-zh-btn {
    padding: 0 10px;
    font-size: 13px;
  }
  .trans-block {
    padding: 8px 10px;
  }
}
</style>
