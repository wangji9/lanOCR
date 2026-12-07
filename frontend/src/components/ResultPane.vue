<template>
  <section class="result-pane">
    <!-- Single 54px Top Toolbar aligned pixel-for-pixel with SourcePane and TranslatePane -->
    <div class="pane-bar">
      <div class="pill-tabs">
        <button :class="{ on: store.resultTab === 'doc' }" @click="store.resultTab = 'doc'">
          <Icon name="docText" :size="17" />
          文档解析
        </button>
        <button :class="{ on: store.resultTab === 'translate' }" @click="openTranslateTab">
          <Icon name="translate" :size="17" />
          翻译
        </button>
        <button :class="{ on: store.resultTab === 'json' }" @click="store.resultTab = 'json'">
          <Icon name="code" :size="17" />
          JSON
        </button>
        <button :class="{ on: store.resultTab === 'edit' }" @click="store.resultTab = 'edit'">
          <Icon name="edit" :size="17" />
          校对
        </button>
        <button :class="{ on: store.resultTab === 'summary' }" @click="openSummaryTab">
          <Icon name="sparkles" :size="17" />
          AI总结
        </button>
        <button :class="{ on: store.resultTab === 'map' }" @click="openMapTab">
          <Icon name="mapPin" :size="17" />
          地图
        </button>
        <button :class="{ on: store.resultTab === 'kg' }" @click="openKgTab">
          <Icon name="network" :size="17" />
          知识图谱
        </button>
        <button :class="{ on: store.resultTab === 'chat' }" @click="store.resultTab = 'chat'">
          <Icon name="chat" :size="17" />
          智能对话
        </button>
      </div>

      <div class="bar-actions">
        <button
          class="icon-btn"
          :class="{ on: searchOpen || Boolean(store.docSearchHits.length) }"
          title="检索本文内容"
          @click="searchOpen = !searchOpen"
        >
          <Icon name="search" :size="18" />
        </button>
        <button
          class="icon-btn"
          :class="{ on: store.configDrawerOpen }"
          title="参数与排版设置"
          @click="store.configDrawerOpen = !store.configDrawerOpen"
        >
          <Icon name="sliders" :size="18" />
        </button>
        <button
          class="icon-btn"
          title="重新识别"
          :disabled="!doc || doc.status === 'processing'"
          @click="doc && store.reprocess(doc.id)"
        >
          <Icon name="refresh" :size="18" />
        </button>
        <button
          class="icon-btn"
          :title="copied ? '已复制' : '复制本页'"
          :disabled="!page"
          @click="copyAll"
        >
          <Icon :name="copied ? 'check' : 'copy'" :size="18" />
        </button>
        <button
          class="icon-btn"
          title="导出文档"
          :disabled="!doc || doc.status !== 'completed'"
          @click="doc && store.openExport([doc.id])"
        >
          <Icon name="download" :size="18" />
        </button>
      </div>
    </div>

    <div
      ref="resultBodyRef"
      class="result-body"
      :class="`paper-${store.reader.paperTheme}`"
      @scroll="onResultScroll"
    >
      <!-- Collapsible In-Document Search Bar -->
      <div v-if="searchOpen || store.docSearchHits.length" class="doc-search-bar">
        <input
          v-model="store.docSearchQuery"
          class="input doc-search-input"
          placeholder="输入关键词检索当前文档..."
          @keyup.enter="store.runDocSearch()"
        />
        <button class="btn btn-primary doc-search-go" @click="store.runDocSearch()">检索</button>
        <template v-if="store.docSearchHits.length">
          <span class="hit-cnt">{{ store.docSearchCursor + 1 }}/{{ store.docSearchHits.length }}</span>
          <button class="icon-btn" title="上一处" @click="store.stepDocSearch(-1)">
            <Icon name="chevronLeft" :size="17" />
          </button>
          <button class="icon-btn" title="下一处" @click="store.stepDocSearch(1)">
            <Icon name="chevronRight" :size="17" />
          </button>
        </template>
        <button class="icon-btn" title="关闭检索" @click="closeDocSearch">
          <Icon name="close" :size="16" />
        </button>
      </div>

      <div v-if="!doc" class="empty">暂无文档</div>

      <div v-else-if="(doc.status === 'processing' || doc.status === 'queued') && !page" class="empty">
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

      <template v-else>
        <div v-if="doc.status === 'processing' || doc.status === 'queued'" class="live-ocr-banner">
          <div class="live-ocr-row">
            <span>{{ doc.stage }}（已完成 {{ doc.processed_pages }}/{{ doc.page_count || '?' }} 页）</span>
            <strong>{{ Math.round(doc.progress) }}%</strong>
          </div>
          <div class="progress mini-prog"><i :style="{ width: `${doc.progress}%` }" /></div>
        </div>

        <!-- AI Summary Tab -->
        <div v-if="store.resultTab === 'summary'" class="ai-panel">
        <div class="ai-bar">
          <div class="seg">
            <button :class="{ on: store.summaryScope === 'document' }" @click="selectSummaryScope('document')">
              整篇总结
            </button>
            <button :class="{ on: store.summaryScope === 'page' }" @click="selectSummaryScope('page')">
              每页总结
            </button>
            <button :class="{ on: store.summaryScope === 'section' }" @click="selectSummaryScope('section')">
              分章总结
            </button>
          </div>
          <button
            class="btn btn-primary"
            :disabled="store.summaryLoading"
            @click="store.generateSummaries(store.summaryScope, true)"
          >
            {{ store.summaryLoading ? '生成中...' : '生成总结' }}
          </button>
        </div>

        <div v-if="store.summaryLoading && !activeSummaries.length" class="empty">
          正在生成 AI 总结...
        </div>
        <div v-else-if="!activeSummaries.length" class="empty">
          <button class="btn btn-primary" @click="store.generateSummaries(store.summaryScope, false)">
            立即生成{{ summaryScopeLabel }}
          </button>
        </div>
        <div v-else class="summary-list">
          <article
            v-for="item in activeSummaries"
            :key="item.id"
            class="summary-card"
            @click="onClickSummary(item)"
          >
            <h3>{{ item.title }}</h3>
            <p class="sum-text">{{ item.content }}</p>
          </article>
        </div>
      </div>

      <!-- Document Interactive Geo Map Tab -->
      <div v-else-if="store.resultTab === 'map'" class="map-panel">
        <div class="ai-bar">
          <div class="map-head-title">
            <strong>文档地名空间定位</strong>
            <span class="map-head-sub">自动提取文献中的古今地名并在真实地图标注坐标与原句出处</span>
          </div>
          <button
            class="btn btn-primary"
            :disabled="store.docGeoLoading || doc.status !== 'completed'"
            @click="store.loadDocumentGeoMap(true)"
          >
            {{ store.docGeoLoading ? '定位识别中...' : '重新识别地名' }}
          </button>
        </div>

        <div v-if="store.docGeoLoading && !store.docGeoMap?.points?.length" class="empty">
          正在扫描全文地名并校对地理坐标...
        </div>
        <div v-else-if="!store.docGeoMap || !store.docGeoMap.points?.length" class="empty map-empty-box">
          <span>{{ store.docGeoMap?.summary || '点击下方按钮扫描当前文档中的地名并渲染交互式地图' }}</span>
          <button
            class="btn btn-primary"
            :disabled="store.docGeoLoading || doc.status !== 'completed'"
            @click="store.loadDocumentGeoMap(true)"
          >
            立即识别文档地名与地图
          </button>
        </div>
        <GeoMapCard
          v-else
          :map-data="store.docGeoMap"
          :tall="true"
          @jump="onDocGeoJump"
          @ask-agent="onDocGeoAskAgent"
        />
      </div>

      <!-- Document Project Knowledge Graph Tab -->
      <div v-else-if="store.resultTab === 'kg'" class="map-panel">
        <div class="ai-bar">
          <div class="map-head-title">
            <strong>单项目本体知识图谱（并同步融入全局图谱）</strong>
            <span class="map-head-sub">基于图书馆统一领域本体抽取三元组与语义关系，支持点击节点溯源与 GraphRAG 追问</span>
          </div>
          <button
            class="btn btn-primary"
            :disabled="store.docKgLoading || doc.status !== 'completed'"
            @click="store.loadDocumentKg(true)"
          >
            {{ store.docKgLoading ? '抽取三元组中...' : '重抽并同步全局图谱' }}
          </button>
        </div>

        <div v-if="store.docKgLoading && !store.docKgGraph?.nodes?.length" class="empty">
          正在基于领域本体挖掘本文档实体与三元组关系...
        </div>
        <div v-else-if="!store.docKgGraph || !store.docKgGraph.nodes?.length" class="empty map-empty-box">
          <span>{{ store.docKgGraph?.summary || '点击上方按钮抽取当前项目文献的本体知识图谱' }}</span>
          <button
            class="btn btn-primary"
            :disabled="store.docKgLoading || doc.status !== 'completed'"
            @click="store.loadDocumentKg(true)"
          >
            立即生成本文知识图谱
          </button>
        </div>
        <ForceKnowledgeGraph
          v-else
          :graph="store.docKgGraph"
          :ontology="store.libraryOntology"
          :tall="true"
          @jump="onDocGeoJump"
          @ask-agent="onDocGeoAskAgent"
        />
      </div>

      <!-- Grounded Q&A Chat Tab -->
      <div v-else-if="store.resultTab === 'chat'" class="chat-panel">
        <div ref="chatListRef" class="chat-messages">
          <div v-if="!store.chatMessages.length" class="chat-starter">
            <h3>基于当前文档智能问答</h3>
            <div class="starter-chips">
              <button class="btn" @click="askStarter('请概括这篇文档的核心主题与主要情节。')">
                概括核心内容
              </button>
              <button class="btn" @click="askStarter('文档中出现了哪些主要人物、地点与事件？')">
                提取关键实体
              </button>
              <button class="btn" @click="askStarter('请列出本页或全文的关键细节与结论。')">
                关键细节梳理
              </button>
            </div>
          </div>

          <div
            v-for="msg in store.chatMessages"
            :key="msg.id"
            class="chat-msg"
            :class="msg.role"
          >
            <div class="msg-bubble">
              <template v-if="msg.content">{{ msg.content }}</template>
              <span v-else class="stream-wait">正在检索文档并生成回答...</span>
              <span
                v-if="store.chatSending && store.streamingMsgId === msg.id"
                class="stream-cursor"
              />
            </div>
            <div v-if="msg.citations?.length" class="cites-row">
              <button
                v-for="c in msg.citations"
                :key="c.block_id + c.page_index"
                class="chip cite-btn"
                @click="store.jumpToSearchHit({ page_index: c.page_index, block_id: c.block_id })"
              >
                第 {{ c.page_number }} 页
              </button>
            </div>
          </div>
        </div>

        <form class="chat-input-bar" @submit.prevent="submitChat">
          <input
            v-model="chatInput"
            class="input chat-input"
            placeholder="针对文档内容提问..."
            :disabled="store.chatSending"
          />
          <button type="submit" class="btn btn-primary" :disabled="store.chatSending || !chatInput.trim()">
            <Icon name="send" :size="18" />
            发送
          </button>
          <button
            v-if="store.chatMessages.length"
            type="button"
            class="btn"
            @click="store.clearChat()"
          >
            清空
          </button>
        </form>
      </div>

      <div v-else-if="!page" class="empty">暂无内容</div>

      <!-- JSON view -->
      <pre v-else-if="store.resultTab === 'json'" class="json-sheet">{{ formattedJson }}</pre>

      <!-- Document Parsing / 3-Pane OCR Center / Inline Edit -->
      <article v-else class="doc-sheet" :style="sheetStyle">
        <div class="doc-meta-strip">
          <div v-if="doc.languages.length" class="lang-summary-line">
            <span class="lang-k">识别语种：</span>
            <span v-for="(l, idx) in doc.languages" :key="l.code">
              <template v-if="idx > 0"> · </template>{{ l.name }}
              <template v-if="l.native && l.native !== l.name">（{{ l.native }}）</template>
              {{ Math.round(l.ratio * 100) }}%
            </span>
          </div>
          <div v-if="store.resultTab === 'doc'" class="trans-status-bar">
            <div v-if="doc.translation_status === 'translating'" class="doc-trans-prog">
              <div class="prog-row">
                <span class="lang-k">
                  {{ translateModelLabel }} 译为中文（{{ doc.translated_pages || 0 }}/{{ doc.page_count || '?' }} 页 · {{ Math.round(doc.translation_progress || 0) }}%）
                </span>
              </div>
              <div class="progress mini-prog">
                <i :style="{ width: `${Math.max(4, doc.translation_progress || 0)}%` }" />
              </div>
            </div>
            <button
              v-else
              class="btn"
              @click="store.triggerTranslate(doc.translation_status === 'completed')"
            >
              <Icon name="translate" :size="17" />
              {{ doc.translation_status === 'completed' ? '重新译为中文' : '译为中文' }}
            </button>
          </div>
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

          <!-- Edit mode (both OCR text and Chinese translation editable) -->
          <template v-if="store.resultTab === 'edit'">
            <div class="edit-wrap">
              <textarea v-model="drafts[blk.id]" class="edit-box" rows="3" />
              <textarea
                v-if="zhDrafts[blk.id] !== undefined"
                v-model="zhDrafts[blk.id]"
                class="edit-box"
                rows="2"
                placeholder="中文译文..."
              />
              <div class="edit-foot">
                <button class="btn" @click.stop="saveDraft(blk)">
                  {{ savedId === blk.id ? '已保存' : '保存修改' }}
                </button>
              </div>
            </div>
          </template>

          <template v-else>
            <figure v-if="blk.image_url" class="r-figure" :style="figStyle">
              <img
                :src="blk.image_url"
                :alt="BLOCK_LABEL_ZH[blk.block_label] || '文档图像'"
                loading="lazy"
              />
              <figcaption v-if="textOf(blk)" class="r-fig-cap">{{ textOf(blk) }}</figcaption>
            </figure>
            <h1 v-else-if="blk.block_label === 'doc_title'" class="r-h1">{{ textOf(blk) }}</h1>
            <h2 v-else-if="blk.block_label === 'section_title'" class="r-h2">{{ textOf(blk) }}</h2>
            <div v-else-if="blk.block_label === 'table'" class="r-table" v-html="renderTable(textOf(blk))" />
            <div v-else-if="blk.block_label === 'formula'" class="r-formula" v-html="renderFormula(textOf(blk))" />
            <div v-else-if="blk.block_label === 'seal'" class="r-seal">{{ textOf(blk) }}</div>
            <p v-else class="r-p">{{ textOf(blk) }}</p>

            <!-- Auto-displayed Chinese translation directly beneath parsed content in 文档解析 tab -->
            <div
              v-if="
                store.resultTab === 'doc' &&
                store.reader.showInlineTranslation &&
                blk.translated_content &&
                blk.translated_content.trim() !== textOf(blk).trim()
              "
              class="inline-zh"
            >
              <span class="inline-zh-label">中文译文</span>
              <div v-if="blk.block_label === 'table'" class="r-table" v-html="renderTable(blk.translated_content)" />
              <p v-else class="inline-zh-text">{{ blk.translated_content }}</p>
            </div>
          </template>
        </div>
      </article>
      </template>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import katex from 'katex'
import Icon from './Icon.vue'
import GeoMapCard from './GeoMapCard.vue'
import ForceKnowledgeGraph from './ForceKnowledgeGraph.vue'
import { useOcrStore } from '@/stores/ocrStore'
import { BLOCK_LABEL_ZH, type BlockItem, type SummaryItem, type SummaryScope } from '@/types/ocr'

const store = useOcrStore()
const copied = ref(false)
const savedId = ref<string | null>(null)
const searchOpen = ref(false)
const chatInput = ref('')
const chatListRef = ref<HTMLElement | null>(null)
const resultBodyRef = ref<HTMLElement | null>(null)
const drafts = reactive<Record<string, string>>({})
const zhDrafts = reactive<Record<string, string>>({})
let suppressScroll = false

const doc = computed(() => store.activeDocument)
const page = computed(() => store.currentPage)
const translateModelLabel = computed(() => {
  if (store.systemStatus?.active_ai_profile_id === 'local') {
    return store.systemStatus?.translate_model || 'HY-MT1.5-7B'
  }
  return store.systemStatus?.active_ai_label || '外部翻译模型'
})

const activeSummaries = computed(() => store.summariesByScope[store.summaryScope] || [])
const summaryScopeLabel = computed(() => {
  if (store.summaryScope === 'page') return '每页总结'
  if (store.summaryScope === 'section') return '分章总结'
  return '整篇总结'
})

watch(
  page,
  (p) => {
    if (!p) return
    for (const blk of p.blocks) {
      drafts[blk.id] = textOf(blk)
      zhDrafts[blk.id] = blk.translated_content || ''
    }
  },
  { immediate: true }
)

watch(
  () => {
    const msgs = store.chatMessages
    const last = msgs[msgs.length - 1]
    return `${msgs.length}:${last ? last.content.length : 0}`
  },
  async () => {
    await nextTick()
    if (chatListRef.value) {
      chatListRef.value.scrollTop = chatListRef.value.scrollHeight
    }
  }
)

watch(
  () => store.scrollSyncState.seq,
  () => {
    const st = store.scrollSyncState
    if (!st.origin || st.origin === 'result' || !resultBodyRef.value) return
    const el = resultBodyRef.value
    const max = Math.max(1, el.scrollHeight - el.clientHeight)
    suppressScroll = true
    el.scrollTop = st.ratio * max
    window.requestAnimationFrame(() => {
      suppressScroll = false
    })
  }
)

function onResultScroll() {
  if (suppressScroll || !resultBodyRef.value) return
  const el = resultBodyRef.value
  const max = el.scrollHeight - el.clientHeight
  if (max > 10) {
    store.emitScrollSync('result', el.scrollTop / max)
  }
}

function closeDocSearch() {
  searchOpen.value = false
  store.docSearchQuery = ''
  store.docSearchHits = []
}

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
        translated_zh: b.translated_content || '',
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

function openTranslateTab() {
  store.resultTab = 'translate'
  if (typeof window !== 'undefined' && window.innerWidth <= 960) {
    store.mobilePane = 'translate'
  }
  if (doc.value && doc.value.translation_status === 'none' && doc.value.status === 'completed') {
    store.triggerTranslate(false)
  }
}

function openSummaryTab() {
  store.resultTab = 'summary'
  if (doc.value && !store.summariesByScope[store.summaryScope]?.length && doc.value.status === 'completed') {
    store.generateSummaries(store.summaryScope, false)
  }
}

function openMapTab() {
  store.resultTab = 'map'
  if (doc.value && !store.docGeoMap && doc.value.status === 'completed') {
    void store.loadDocumentGeoMap(false)
  }
}

function openKgTab() {
  store.resultTab = 'kg'
  if (doc.value && !store.docKgGraph && doc.value.status === 'completed') {
    void store.loadDocumentKg(false)
  }
  if (!store.libraryOntology) {
    void store.loadLibraryOntology(false)
  }
}

function onDocGeoJump(payload: { document_id: string; page_index: number; block_id: string }) {
  store.resultTab = 'doc'
  store.jumpToSearchHit({ page_index: payload.page_index, block_id: payload.block_id })
}

function onDocGeoAskAgent(prompt: string) {
  if (doc.value?.id) {
    store.openGlobalRag('current', [doc.value.id])
  } else {
    store.openGlobalRag('all', [])
  }
  void store.sendGlobalRag(prompt)
}

function selectSummaryScope(scope: SummaryScope) {
  store.summaryScope = scope
  if (doc.value && !store.summariesByScope[scope]?.length && doc.value.status === 'completed') {
    store.generateSummaries(scope, false)
  }
}

function onClickSummary(item: SummaryItem) {
  const p = Number(item.ref_key)
  if (!Number.isNaN(p) && p >= 0) {
    store.activePageIndex = p
  }
}

async function askStarter(q: string) {
  await store.sendChat(q)
}

async function submitChat() {
  const q = chatInput.value.trim()
  if (!q) return
  chatInput.value = ''
  await store.sendChat(q)
}

function esc(raw: string): string {
  return raw.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

function renderTable(raw: string): string {
  if (!raw) return ''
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
  await store.saveBlockEdit(blk.id, {
    edited_content: drafts[blk.id] ?? '',
    translated_content: zhDrafts[blk.id] ?? '',
  })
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
  container-type: inline-size;
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  height: 100%;
  background: var(--c-panel);
  overflow: hidden;
}

.pane-bar {
  height: var(--bar-h);
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 0 10px;
  background: var(--c-panel);
  border-bottom: 1px solid var(--c-border);
  overflow: hidden;
}

.pane-bar .pill-tabs {
  display: flex;
  flex: 1 1 0;
  min-width: 0;
  flex-wrap: nowrap;
  gap: 2px;
  overflow-x: auto;
  scrollbar-width: none;
}
.pane-bar .pill-tabs::-webkit-scrollbar {
  display: none;
}
.pane-bar .pill-tabs button {
  flex-shrink: 0;
  white-space: nowrap;
  gap: 4px;
  padding: 0 8px;
}

.bar-actions {
  display: flex;
  align-items: center;
  gap: 2px;
  flex-shrink: 0;
  padding-left: 8px;
  border-left: 1px solid var(--c-border);
  background: var(--c-panel);
}

@container (max-width: 780px) {
  .pane-bar .pill-tabs button :deep(svg) {
    display: none;
  }
  .pane-bar .pill-tabs button {
    padding: 0 7px;
  }
}

@container (max-width: 560px) {
  .pane-bar {
    height: auto;
    flex-wrap: wrap;
    gap: 6px;
    padding: 6px 8px;
  }
  .pane-bar .pill-tabs {
    flex: 1 1 100%;
    justify-content: space-between;
  }
  .pane-bar .pill-tabs button {
    padding: 0 6px;
    height: 30px;
    font-size: 13px;
  }
  .bar-actions {
    width: 100%;
    padding: 4px 0 0;
    border-left: none;
    border-top: 1px solid var(--c-border);
    justify-content: flex-end;
    gap: 6px;
  }
  .bar-actions .icon-btn {
    width: 30px;
    height: 30px;
  }
}

.doc-search-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  margin-bottom: 12px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  border-radius: 10px;
}
.doc-search-input {
  flex: 1;
  min-width: 0;
  height: 34px;
}
.doc-search-go {
  height: 34px;
  padding: 0 12px;
}
.hit-cnt {
  white-space: nowrap;
  color: var(--c-accent);
  font-weight: 600;
}

.doc-trans-prog {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 220px;
}
.live-ocr-banner {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px 14px;
  margin-bottom: 14px;
  border-radius: 10px;
  background: var(--c-accent-soft);
  border: 1px solid var(--c-accent-line);
  color: var(--c-accent);
}
.live-ocr-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-weight: 600;
}
.mini-prog {
  height: 5px;
}

.result-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 18px clamp(14px, 1.8vw, 24px) 48px;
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
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  color: var(--c-text-3);
}
.failed-box {
  color: var(--c-danger);
}

.progress-card {
  width: min(340px, 100%);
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

.doc-meta-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--c-border);
}
.lang-summary-line {
  color: var(--c-text-2);
}
.lang-k {
  color: var(--c-accent);
  font-weight: 700;
}

.r-figure {
  margin: 6px 0;
}
.r-figure img {
  display: block;
  max-width: min(100%, 680px);
  height: auto;
  border-radius: 10px;
  border: 1px solid var(--c-border);
  box-shadow: var(--shadow-sm);
}
.r-fig-cap {
  margin-top: 8px;
  color: var(--c-text-2);
}

.res-block {
  position: relative;
  padding: 10px 14px;
  border-radius: 10px;
  border: 1px solid transparent;
  cursor: pointer;
  transition: border-color 0.2s var(--ease), background-color 0.2s var(--ease);
}
.res-block.active {
  border-color: var(--c-accent-line);
  background: rgba(49, 81, 216, 0.05);
}

.res-tag {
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

.inline-zh {
  margin-top: 8px;
  padding: 8px 12px;
  border-left: 3px solid var(--c-accent);
  background: var(--c-bg);
  border-radius: 0 6px 6px 0;
}
.inline-zh-label {
  display: inline-block;
  color: var(--c-accent);
  font-weight: 700;
  margin-bottom: 4px;
}
.inline-zh-text {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  color: var(--c-text-2);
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
  font-weight: 600;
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
  font-weight: 600;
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
  font-family: var(--font-mono);
  font-size: var(--fs-base);
  line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-word;
}

/* AI Summary */
.ai-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.map-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.map-head-title {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.map-head-sub {
  font-size: 12px;
  color: var(--c-muted);
}
.map-empty-box {
  flex-direction: column;
  gap: 12px;
  text-align: center;
}
.ai-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}
.summary-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.summary-card {
  padding: 16px;
  border-radius: 8px;
  border: 1px solid var(--c-border);
  background: var(--c-bg);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.summary-card:hover {
  border-color: var(--c-accent);
}
.sum-text {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}

/* Q&A Chat */
.chat-panel {
  height: 100%;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.chat-messages {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.chat-starter {
  padding: 28px 16px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
}
.starter-chips {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
}
.chat-msg {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.chat-msg.user {
  align-items: flex-end;
}
.chat-msg.assistant {
  align-items: flex-start;
}
.msg-bubble {
  max-width: 90%;
  padding: 12px 16px;
  border-radius: 12px;
  white-space: pre-wrap;
  word-break: break-word;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  box-shadow: var(--shadow-sm);
}
.stream-wait {
  color: var(--c-text-3);
}
.stream-cursor {
  display: inline-block;
  width: 2px;
  height: 1.05em;
  margin-left: 3px;
  vertical-align: text-bottom;
  background: var(--c-accent);
  animation: blinkCursor 0.9s steps(2, start) infinite;
}
@keyframes blinkCursor {
  0%, 49% {
    opacity: 1;
  }
  50%, 100% {
    opacity: 0;
  }
}
.chat-msg.user .msg-bubble {
  background: var(--c-accent);
  border-color: var(--c-accent);
  color: #fff;
}
.cites-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.cite-btn {
  cursor: pointer;
  color: var(--c-accent);
  border-color: var(--c-accent-line);
}
.chat-input-bar {
  display: flex;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px solid var(--c-border);
}
.chat-input {
  flex: 1;
  min-width: 0;
}

@media (max-width: 1200px) {
  .model-tab {
    display: none;
  }
  .doc-search-input {
    width: 140px;
  }
}

@media (max-width: 600px) {
  .result-body {
    padding: 12px 12px 28px;
  }
  .doc-search-bar {
    flex-wrap: wrap;
    padding: 8px 10px;
  }
  .doc-search-input {
    flex: 1 1 160px;
    width: auto;
  }
  .msg-bubble {
    max-width: 94%;
    padding: 10px 12px;
  }
  .res-block {
    padding: 8px 10px;
  }
}
</style>
