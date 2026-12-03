<template>
  <section class="result-pane panel">
    <div class="panel-header">
      <h2>识别结果</h2>
      <div class="mode-group">
        <button
          class="btn"
          :class="{ 'btn-active': store.resultViewMode === 'original' }"
          @click="store.resultViewMode = 'original'"
        >
          对照排版
        </button>
        <button
          class="btn"
          :class="{ 'btn-active': store.resultViewMode === 'reading' }"
          @click="store.resultViewMode = 'reading'"
        >
          阅读排版
        </button>
        <button
          class="btn"
          :class="{ 'btn-active': store.resultViewMode === 'edit' }"
          @click="store.resultViewMode = 'edit'"
        >
          编辑校对
        </button>
        <button class="btn" :disabled="!page" @click="copyPageText">
          {{ copied ? '已复制' : '复制本页' }}
        </button>
      </div>
    </div>

    <TypographyBar />

    <div class="result-scroll" :class="`theme-${store.typography.paperTheme}`">
      <div v-if="!page" class="empty-state">暂无识别结果</div>

      <!-- Mode 1: Original-aligned spatial layout -->
      <div
        v-else-if="store.resultViewMode === 'original'"
        class="ocr-content-sheet original-layout-sheet"
        :style="sheetStyle"
      >
        <div
          v-for="blk in page.blocks"
          :key="blk.id"
          :id="`ocr-block-${blk.id}`"
          class="ocr-block spatial-card"
          :class="{
            highlighted: isHighlighted(blk.id),
            bordered: store.typography.showBlockBorders,
          }"
          :style="originalBlockStyle(blk)"
          @mouseenter="store.hoveredBlockId = blk.id"
          @mouseleave="store.hoveredBlockId = null"
          @click="store.activeBlockId = blk.id"
        >
          <div class="block-meta-row">
            <span class="badge badge-indigo">
              {{ blk.block_order + 1 }} · {{ BLOCK_LABEL_ZH[blk.block_label] || blk.block_label }}
            </span>
            <span
              v-if="store.typography.showLanguageTags && blk.language_name"
              class="badge badge-seal"
            >
              {{ formatLangTag(blk) }}
            </span>
          </div>

          <div
            v-if="blk.block_label === 'table'"
            class="rendered-table"
            v-html="renderTableHtml(effectiveContent(blk))"
          />
          <div
            v-else-if="blk.block_label === 'formula'"
            class="rendered-formula"
            v-html="renderFormulaHtml(effectiveContent(blk))"
          />
          <div v-else-if="blk.block_label === 'seal'" class="seal-box">
            {{ effectiveContent(blk) }}
          </div>
          <div
            v-else
            :class="blockTextClass(blk.block_label)"
            class="block-body-text"
          >
            {{ effectiveContent(blk) }}
          </div>
        </div>
      </div>

      <!-- Mode 2: Reading-optimized editorial flow -->
      <article
        v-else-if="store.resultViewMode === 'reading'"
        class="ocr-content-sheet reading-sheet"
        :style="sheetStyle"
      >
        <div
          v-for="blk in readingBlocks"
          :key="blk.id"
          :id="`ocr-block-${blk.id}`"
          class="ocr-block reading-block"
          :class="{
            highlighted: isHighlighted(blk.id),
            bordered: store.typography.showBlockBorders,
          }"
          @mouseenter="store.hoveredBlockId = blk.id"
          @mouseleave="store.hoveredBlockId = null"
          @click="store.activeBlockId = blk.id"
        >
          <div v-if="store.typography.showLanguageTags && blk.language_name" class="reading-lang-row">
            <span class="badge badge-seal">{{ formatLangTag(blk) }}</span>
          </div>

          <h1 v-if="blk.block_label === 'doc_title'" class="ocr-doc-h1">
            {{ effectiveContent(blk) }}
          </h1>
          <h2 v-else-if="blk.block_label === 'section_title'" class="ocr-doc-h2">
            {{ effectiveContent(blk) }}
          </h2>
          <div
            v-else-if="blk.block_label === 'table'"
            class="rendered-table"
            v-html="renderTableHtml(effectiveContent(blk))"
          />
          <div
            v-else-if="blk.block_label === 'formula'"
            class="rendered-formula"
            v-html="renderFormulaHtml(effectiveContent(blk))"
          />
          <div v-else-if="blk.block_label === 'seal'" class="seal-box">
            {{ effectiveContent(blk) }}
          </div>
          <p v-else class="ocr-paragraph">
            {{ effectiveContent(blk) }}
          </p>
        </div>
      </article>

      <!-- Mode 3: Inline Edit & Proofread -->
      <div
        v-else
        class="ocr-content-sheet edit-sheet"
        :style="sheetStyle"
      >
        <div
          v-for="blk in page.blocks"
          :key="blk.id"
          :id="`ocr-block-${blk.id}`"
          class="edit-card"
          :class="{ highlighted: isHighlighted(blk.id) }"
          @mouseenter="store.hoveredBlockId = blk.id"
          @mouseleave="store.hoveredBlockId = null"
          @click="store.activeBlockId = blk.id"
        >
          <div class="edit-card-header">
            <div class="block-meta-row">
              <span class="badge badge-indigo">
                {{ blk.block_order + 1 }} · {{ BLOCK_LABEL_ZH[blk.block_label] || blk.block_label }}
              </span>
              <span v-if="blk.language_name" class="badge badge-seal">
                {{ formatLangTag(blk) }}
              </span>
            </div>
            <button
              class="btn btn-primary"
              :disabled="savingId === blk.id"
              @click.stop="saveEdit(blk)"
            >
              {{ savedId === blk.id ? '已保存' : savingId === blk.id ? '保存中...' : '保存修改' }}
            </button>
          </div>
          <textarea
            v-model="draftMap[blk.id]"
            class="edit-textarea"
            rows="4"
          />
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import katex from 'katex'
import TypographyBar from './TypographyBar.vue'
import { useOcrStore } from '@/stores/ocrStore'
import { BLOCK_LABEL_ZH, type BlockItem } from '@/types/ocr'

const store = useOcrStore()
const copied = ref(false)
const savingId = ref<string | null>(null)
const savedId = ref<string | null>(null)
const draftMap = reactive<Record<string, string>>({})

const page = computed(() => store.currentPage)

const readingBlocks = computed(() => {
  if (!page.value) return []
  return page.value.blocks.filter(
    (b) => b.block_label !== 'header' && b.block_label !== 'footer'
  )
})

watch(
  page,
  (p) => {
    if (!p) return
    for (const blk of p.blocks) {
      draftMap[blk.id] = effectiveContent(blk)
    }
  },
  { immediate: true }
)

const sheetStyle = computed(() => {
  const presetMap: Record<string, string> = {
    classic: 'var(--font-serif-classic)',
    editorial: 'var(--font-serif-editorial)',
    multilingual: 'var(--font-serif-multilingual)',
  }
  return {
    fontFamily: presetMap[store.typography.serifPreset] || 'var(--font-serif-classic)',
    fontSize: `${Math.max(14, store.typography.fontSizePt)}pt`,
    lineHeight: String(store.typography.lineHeight),
    letterSpacing: store.typography.letterSpacing === 'wide' ? '0.06em' : '0.01em',
  }
})

function effectiveContent(blk: BlockItem): string {
  return blk.edited_content !== null && blk.edited_content !== undefined
    ? blk.edited_content
    : blk.content
}

function isHighlighted(id: string): boolean {
  return store.activeBlockId === id || store.hoveredBlockId === id
}

function formatLangTag(blk: BlockItem): string {
  if (blk.language_native && blk.language_native !== blk.language_name) {
    return `${blk.language_name} · ${blk.language_native}`
  }
  return blk.language_name
}

function originalBlockStyle(blk: BlockItem) {
  if (!page.value || !page.value.width) return {}
  const x1 = blk.bbox?.[0] || 0
  const leftPct = Math.max(0, Math.min(18, (x1 / page.value.width) * 50))
  return {
    marginLeft: `${leftPct.toFixed(1)}%`,
    width: `${(100 - leftPct).toFixed(1)}%`,
  }
}

function blockTextClass(label: string) {
  if (label === 'doc_title') return 'ocr-doc-h1'
  if (label === 'section_title') return 'ocr-doc-h2'
  return ''
}

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
}

function renderTableHtml(raw: string): string {
  if (/<table[\s>]/i.test(raw)) {
    return raw.replace(/<script[\s\S]*?<\/script>/gi, '')
  }
  const lines = raw
    .split('\n')
    .map((l) => l.trim())
    .filter((l) => l.includes('|'))
  const dataLines = lines.filter((l) => !/^\|?[\s\-:|]+\|?$/.test(l))
  if (!dataLines.length) {
    return `<p>${escapeHtml(raw)}</p>`
  }
  const rowsHtml = dataLines
    .map((ln, idx) => {
      const cells = ln
        .replace(/^\|/, '')
        .replace(/\|$/, '')
        .split('|')
        .map((c) => c.trim())
      const tag = idx === 0 ? 'th' : 'td'
      return `<tr>${cells.map((c) => `<${tag}>${escapeHtml(c)}</${tag}>`).join('')}</tr>`
    })
    .join('')
  return `<table>${rowsHtml}</table>`
}

function renderFormulaHtml(raw: string): string {
  const cleaned = raw.replace(/^\$\$|\$\$$/g, '').trim()
  try {
    return katex.renderToString(cleaned, {
      displayMode: true,
      throwOnError: false,
    })
  } catch {
    return `<div>${escapeHtml(raw)}</div>`
  }
}

async function saveEdit(blk: BlockItem) {
  savingId.value = blk.id
  try {
    await store.saveBlockEdit(blk.id, draftMap[blk.id] ?? '')
    savedId.value = blk.id
    window.setTimeout(() => {
      if (savedId.value === blk.id) savedId.value = null
    }, 1800)
  } finally {
    savingId.value = null
  }
}

async function copyPageText() {
  if (!page.value) return
  const text = page.value.blocks.map((b) => effectiveContent(b)).join('\n\n')
  await navigator.clipboard.writeText(text)
  copied.value = true
  window.setTimeout(() => (copied.value = false), 1600)
}
</script>

<style scoped>
.result-pane {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 640px;
  overflow: hidden;
}

.mode-group {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.result-scroll {
  flex: 1;
  overflow-y: auto;
  padding: 24px 28px;
  transition: background-color 0.2s ease, color 0.2s ease;
}

.theme-ivory {
  background: #faf8f3;
  color: #1c1917;
}

.theme-parchment {
  background: #f3ead8;
  color: #261d14;
}

.theme-white {
  background: #ffffff;
  color: #111827;
}

.theme-ink {
  background: #1b222c;
  color: #ece6da;
}

.ocr-content-sheet {
  max-width: 960px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.ocr-block {
  padding: 12px 16px;
  border-radius: var(--radius-sm);
  border: 2px solid transparent;
  transition: border-color 0.16s ease, background-color 0.16s ease;
  cursor: pointer;
}

.ocr-block.bordered {
  border-color: rgba(30, 58, 95, 0.28);
}

.ocr-block.highlighted {
  border-color: var(--accent-seal);
  background: rgba(154, 52, 18, 0.08);
}

.spatial-card {
  border-left: 4px solid var(--accent-indigo);
  background: rgba(255, 255, 255, 0.55);
  overflow: hidden;
}

.spatial-card :deep(.badge),
.reading-lang-row :deep(.badge) {
  white-space: normal;
  word-break: break-word;
  max-width: 100%;
}

.theme-ink .spatial-card {
  background: rgba(255, 255, 255, 0.06);
}

.block-meta-row,
.reading-lang-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  flex-wrap: wrap;
}

.ocr-doc-h1 {
  font-size: 1.42em;
  font-weight: 700;
  margin: 4px 0 10px 0;
  line-height: 1.35;
}

.ocr-doc-h2 {
  font-size: 1.22em;
  font-weight: 700;
  margin: 4px 0 8px 0;
  line-height: 1.4;
}

.ocr-paragraph,
.block-body-text {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}

.rendered-table {
  overflow-x: auto;
}

.rendered-table :deep(table) {
  width: 100%;
  border-collapse: collapse;
  margin: 6px 0;
}

.rendered-table :deep(th),
.rendered-table :deep(td) {
  border: 1px solid var(--border-strong);
  padding: 8px 12px;
  text-align: left;
  font-size: inherit;
}

.rendered-table :deep(th) {
  background: rgba(30, 58, 95, 0.1);
  font-weight: 700;
}

.rendered-formula {
  padding: 12px 16px;
  border: 1px solid var(--border-main);
  border-radius: var(--radius-sm);
  background: rgba(255, 255, 255, 0.5);
  overflow-x: auto;
}

.seal-box {
  display: inline-block;
  padding: 6px 16px;
  border: 2px solid var(--accent-seal);
  color: var(--accent-seal);
  font-weight: 700;
  border-radius: var(--radius-sm);
}

.edit-card {
  padding: 14px 16px;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  color: var(--ink-primary);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.edit-card.highlighted {
  border-color: var(--accent-seal);
  border-width: 2px;
}

.edit-card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.edit-textarea {
  width: 100%;
  padding: 12px 14px;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-sm);
  background: var(--bg-elevated);
  color: var(--ink-primary);
  line-height: 1.7;
  resize: vertical;
}

.empty-state {
  padding: 64px 20px;
  text-align: center;
  color: var(--ink-muted);
  font-size: 16pt;
}
</style>
