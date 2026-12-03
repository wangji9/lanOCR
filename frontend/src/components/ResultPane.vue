<template>
  <section class="result-pane">
    <div class="pane-bar">
      <div class="tabs">
        <button :class="{ on: store.resultTab === 'doc' }" @click="store.resultTab = 'doc'">
          文档解析
        </button>
        <button :class="{ on: store.resultTab === 'json' }" @click="store.resultTab = 'json'">
          结构 JSON
        </button>
        <button :class="{ on: editMode }" @click="editMode = !editMode; store.resultTab = 'doc'">
          校对编辑
        </button>
      </div>

      <div class="bar-actions">
        <span v-if="primaryLangLabel" class="chip lang-chip">{{ primaryLangLabel }}</span>

        <!-- Typography popover button -->
        <div class="popover-wrap">
          <button
            class="icon-btn"
            :class="{ on: typoOpen }"
            title="阅读排版设置"
            @click="typoOpen = !typoOpen"
          >
            <Icon name="sliders" :size="19" />
          </button>

          <div v-if="typoOpen" class="typo-popover">
            <div class="pop-row">
              <span>衬线字体</span>
              <select v-model="store.reader.fontPreset" class="select">
                <option value="serif">多语典籍衬线</option>
                <option value="latin">西文刊物衬线</option>
              </select>
            </div>
            <div class="pop-row">
              <span>正文字号</span>
              <select v-model.number="store.reader.fontSizePt" class="select">
                <option :value="14">14pt</option>
                <option :value="15">15pt</option>
                <option :value="16">16pt</option>
                <option :value="18">18pt</option>
                <option :value="20">20pt</option>
              </select>
            </div>
            <div class="pop-row">
              <span>段落行距</span>
              <select v-model.number="store.reader.lineHeight" class="select">
                <option :value="1.6">1.6</option>
                <option :value="1.8">1.8</option>
                <option :value="2.0">2.0</option>
              </select>
            </div>
            <label class="pop-toggle">
              <input v-model="store.reader.showLanguageTags" type="checkbox" />
              <span>显示区块语种标注</span>
            </label>
          </div>
        </div>

        <button class="icon-btn" :title="copied ? '已复制' : '复制本页'" :disabled="!page" @click="copyAll">
          <Icon :name="copied ? 'check' : 'copy'" :size="19" />
        </button>

        <button
          class="icon-btn"
          title="重新识别"
          :disabled="!doc || doc.status === 'processing'"
          @click="doc && store.reprocess(doc.id)"
        >
          <Icon name="refresh" :size="19" />
        </button>

        <button
          class="btn btn-primary"
          :disabled="!doc || doc.status !== 'completed'"
          @click="doc && store.openExport([doc.id])"
        >
          <Icon name="download" :size="18" />
          导出
        </button>
      </div>
    </div>

    <div class="result-body" @click="typoOpen = false">
      <div v-if="!doc" class="empty">暂无文档</div>

      <div v-else-if="doc.status === 'processing' || doc.status === 'queued'" class="empty">
        <div class="progress-card">
          <h3>{{ doc.stage }}</h3>
          <div class="progress"><i :style="{ width: `${doc.progress}%` }" /></div>
          <div class="pct">
            {{ doc.processed_pages }}/{{ doc.page_count || '?' }} 页 · {{ Math.round(doc.progress) }}%
          </div>
        </div>
      </div>

      <div v-else-if="doc.status === 'failed'" class="empty failed-box">
        <Icon name="alert" :size="28" />
        <span>{{ doc.error_message || '解析失败' }}</span>
      </div>

      <div v-else-if="!page" class="empty">暂无内容</div>

      <!-- JSON view -->
      <pre v-else-if="store.resultTab === 'json'" class="json-sheet">{{ formattedJson }}</pre>

      <!-- Document Parsing / Inline Edit view -->
      <article v-else class="doc-sheet" :style="sheetStyle">
        <div v-if="doc.languages.length" class="lang-banner">
          <span v-for="l in doc.languages" :key="l.code" class="chip">
            {{ l.name }}
            <template v-if="l.native && l.native !== l.name">（{{ l.native }}）</template>
            {{ Math.round(l.ratio * 100) }}%
          </span>
        </div>

        <div
          v-for="blk in page.blocks"
          :key="blk.id"
          :id="`result-block-${blk.id}`"
          class="res-block"
          :class="{ active: isHighlighted(blk.id) }"
          @mouseenter="store.hoveredBlockId = blk.id"
          @mouseleave="store.hoveredBlockId = null"
          @click="store.focusBlock(blk.id, 'result')"
        >
          <span v-if="isHighlighted(blk.id)" class="res-tag">
            {{ BLOCK_LABEL_ZH[blk.block_label] || blk.block_label }}
          </span>
          <span
            v-if="store.reader.showLanguageTags && blk.language_name"
            class="chip block-lang-chip"
          >
            {{ blk.language_name }}
          </span>

          <template v-if="editMode">
            <div class="edit-wrap">
              <textarea v-model="drafts[blk.id]" class="edit-box" rows="3" />
              <div class="edit-foot">
                <button class="btn" @click.stop="saveDraft(blk)">
                  {{ savedId === blk.id ? '已保存' : '保存修改' }}
                </button>
              </div>
            </div>
          </template>

          <template v-else>
            <h1 v-if="blk.block_label === 'doc_title'" class="r-h1">{{ textOf(blk) }}</h1>
            <h2 v-else-if="blk.block_label === 'section_title'" class="r-h2">{{ textOf(blk) }}</h2>
            <div v-else-if="blk.block_label === 'table'" class="r-table" v-html="renderTable(textOf(blk))" />
            <div v-else-if="blk.block_label === 'formula'" class="r-formula" v-html="renderFormula(textOf(blk))" />
            <div v-else-if="blk.block_label === 'seal'" class="r-seal">{{ textOf(blk) }}</div>
            <p v-else class="r-p">{{ textOf(blk) }}</p>
          </template>
        </div>
      </article>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import katex from 'katex'
import Icon from './Icon.vue'
import { useOcrStore } from '@/stores/ocrStore'
import { BLOCK_LABEL_ZH, type BlockItem } from '@/types/ocr'

const store = useOcrStore()
const editMode = ref(false)
const typoOpen = ref(false)
const copied = ref(false)
const savedId = ref<string | null>(null)
const drafts = reactive<Record<string, string>>({})

const doc = computed(() => store.activeDocument)
const page = computed(() => store.currentPage)

const primaryLangLabel = computed(() => {
  const first = doc.value?.languages?.[0]
  return first ? `${first.name} ${Math.round(first.ratio * 100)}%` : ''
})

watch(
  page,
  (p) => {
    if (!p) return
    for (const blk of p.blocks) {
      drafts[blk.id] = textOf(blk)
    }
  },
  { immediate: true }
)

const sheetStyle = computed(() => ({
  fontFamily: store.reader.fontPreset === 'latin' ? 'var(--font-serif-latin)' : 'var(--font-serif)',
  fontSize: `${Math.max(14, store.reader.fontSizePt)}pt`,
  lineHeight: String(store.reader.lineHeight),
}))

const formattedJson = computed(() => {
  if (!page.value) return ''
  return JSON.stringify(
    {
      page_index: page.value.page_index,
      detected_quality: page.value.detected_quality,
      languages: page.value.languages,
      blocks: page.value.blocks.map((b) => ({
        order: b.block_order,
        label: b.block_label,
        language: b.language_name || b.language_code,
        bbox: b.bbox,
        content: textOf(b),
      })),
    },
    null,
    2
  )
})

function textOf(blk: BlockItem): string {
  return blk.edited_content ?? blk.content
}

function isHighlighted(id: string): boolean {
  return store.hoveredBlockId === id || store.focusedBlockId === id
}

function esc(raw: string): string {
  return raw.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

function renderTable(raw: string): string {
  if (/<table[\s>]/i.test(raw)) {
    return raw.replace(/<script[\s\S]*?<\/script>/gi, '')
  }
  const rows = raw
    .split('\n')
    .map((l) => l.trim())
    .filter((l) => l.includes('|') && !/^\|?[\s\-:|]+\|?$/.test(l))
  if (!rows.length) return `<p>${esc(raw)}</p>`
  const body = rows
    .map((ln, idx) => {
      const cells = ln.replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim())
      const tag = idx === 0 ? 'th' : 'td'
      return `<tr>${cells.map((c) => `<${tag}>${esc(c)}</${tag}>`).join('')}</tr>`
    })
    .join('')
  return `<table>${body}</table>`
}

function renderFormula(raw: string): string {
  const cleaned = raw.replace(/^\$\$|\$\$$/g, '').trim()
  try {
    return katex.renderToString(cleaned, { displayMode: true, throwOnError: false })
  } catch {
    return `<div>${esc(raw)}</div>`
  }
}

async function saveDraft(blk: BlockItem) {
  await store.saveBlockEdit(blk.id, drafts[blk.id] ?? '')
  savedId.value = blk.id
  window.setTimeout(() => {
    if (savedId.value === blk.id) savedId.value = null
  }, 1500)
}

async function copyAll() {
  if (!page.value) return
  const text = page.value.blocks.map((b) => textOf(b)).join('\n\n')
  await navigator.clipboard.writeText(text)
  copied.value = true
  window.setTimeout(() => (copied.value = false), 1500)
}
</script>

<style scoped>
.result-pane {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  height: 100%;
  background: var(--c-panel);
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

.pane-bar .tabs {
  min-width: 0;
  overflow-x: auto;
  scrollbar-width: none;
}
.pane-bar .tabs::-webkit-scrollbar {
  display: none;
}

.bar-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.lang-chip {
  max-width: 170px;
  overflow: hidden;
  text-overflow: ellipsis;
  display: inline-block;
  line-height: 30px;
}

@media (max-width: 1420px) {
  .lang-chip {
    display: none;
  }
}

.popover-wrap {
  position: relative;
}

.typo-popover {
  position: absolute;
  top: 100%;
  right: 0;
  margin-top: 8px;
  width: 280px;
  padding: 14px;
  border-radius: 8px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  box-shadow: 0 8px 28px rgba(0, 0, 0, 0.12);
  display: flex;
  flex-direction: column;
  gap: 12px;
  z-index: 30;
}

.pop-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.pop-toggle {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}
.pop-toggle input {
  width: 18px;
  height: 18px;
}

.result-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 20px clamp(16px, 2.5vw, 32px) 48px;
}

.empty {
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  color: var(--c-text-3);
}
.failed-box {
  color: var(--c-danger);
}

.progress-card {
  width: 340px;
  padding: 20px;
  background: var(--c-bg);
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

.doc-sheet {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.lang-banner {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--c-border);
}

.res-block {
  position: relative;
  padding: 8px 12px;
  border-radius: 6px;
  border: 1px solid transparent;
  cursor: pointer;
  transition: border-color 0.12s, background-color 0.12s;
}

.res-block.active {
  border-color: var(--c-accent-line);
  background: var(--c-accent-soft);
}

.res-tag {
  position: absolute;
  right: 8px;
  top: 6px;
  padding: 1px 8px;
  background: var(--c-accent);
  color: #fff;
  border-radius: 3px;
  line-height: 1.3;
  white-space: nowrap;
  z-index: 4;
  pointer-events: none;
}

.block-lang-chip {
  margin-bottom: 6px;
}

.r-h1 {
  font-size: 1.45em;
  line-height: 1.35;
}
.r-h2 {
  font-size: 1.2em;
  line-height: 1.4;
}
.r-p {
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
.r-table :deep(th) {
  background: var(--c-bg);
  font-weight: 700;
}

.r-formula {
  padding: 8px 12px;
  background: var(--c-bg);
  border-radius: 6px;
  overflow-x: auto;
}

.r-seal {
  display: inline-block;
  padding: 4px 12px;
  border: 1.5px solid var(--c-accent);
  color: var(--c-accent);
  border-radius: 4px;
  font-weight: 700;
}

.edit-wrap {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.edit-box {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--c-border-strong);
  border-radius: 6px;
  background: var(--c-bg);
  resize: vertical;
}
.edit-foot {
  display: flex;
  justify-content: flex-end;
}

.json-sheet {
  margin: 0;
  padding: 16px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  border-radius: 8px;
  font-family: var(--font-mono-serif);
  font-size: var(--fs-base);
  line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-word;
}

@media (max-width: 720px) {
  .bar-actions .chip {
    display: none;
  }
}
</style>
