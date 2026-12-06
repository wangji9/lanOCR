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
        <h3>全局 RAG 智能体图书馆问答</h3>
        <span class="agent-head-badge">Research Agent</span>
      </div>
      <div class="head-actions" @mousedown.stop>
        <button
          class="icon-btn"
          :class="{ on: settingsOpen }"
          title="RAG 检索与大模型参数设置"
          @click="settingsOpen = !settingsOpen"
        >
          <Icon name="sliders" :size="17" />
        </button>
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
        <button class="btn ctrl-btn" :class="{ 'btn-primary': settingsOpen }" @click="settingsOpen = !settingsOpen">
          {{ settingsOpen ? '收起参数' : 'RAG/模型设置' }}
        </button>
        <button class="btn ctrl-btn" title="新增或诊断 API" @click="openApiSettings">
          API 管理
        </button>
      </div>

      <!-- Inline RAG & LLM Settings Panel -->
      <div v-if="settingsOpen" class="rag-settings-panel">
        <div class="rs-grid">
          <label class="rs-field">
            <span>输出上限 (Max Tokens)</span>
            <select v-model.number="store.ragSettings.max_tokens" class="select rs-select">
              <option :value="2048">2048（约 1400~2000 字）</option>
              <option :value="4096">4096（约 2800~4000 字）</option>
              <option :value="6144">6144（超长详尽 · 推荐）</option>
              <option :value="8192">8192（极限长篇 · 本地可用）</option>
              <option :value="12288">12288（深度长文 · 推荐外部API）</option>
            </select>
          </label>

          <label class="rs-field">
            <span>回答详细风格</span>
            <select v-model="store.ragSettings.detail_level" class="select rs-select">
              <option value="comprehensive">全面详尽（推荐）</option>
              <option value="academic">学术研究综述</option>
              <option value="standard">标准精炼分点</option>
            </select>
          </label>

          <label class="rs-field">
            <span>召回片段总数 (Top-K)</span>
            <select v-model.number="store.ragSettings.top_k" class="select rs-select">
              <option :value="12">Top 12 片段</option>
              <option :value="24">Top 24 片段（推荐）</option>
              <option :value="36">Top 36 片段（广覆盖）</option>
              <option :value="48">Top 48 片段（全库深扫）</option>
            </select>
          </label>

          <label class="rs-field">
            <span>单文档最多片段</span>
            <select v-model.number="store.ragSettings.max_per_doc" class="select rs-select">
              <option :value="2">每篇最多 2 条</option>
              <option :value="3">每篇最多 3 条（推荐）</option>
              <option :value="5">每篇最多 5 条</option>
              <option :value="8">每篇最多 8 条</option>
            </select>
          </label>

          <label class="rs-field">
            <span>最低相似度过滤</span>
            <select v-model.number="store.ragSettings.min_similarity" class="select rs-select">
              <option :value="0">不设下限 (0%)</option>
              <option :value="0.08">8%（跨语种宽容）</option>
              <option :value="0.15">15%（均衡）</option>
              <option :value="0.25">25%（高精度）</option>
            </select>
          </label>

          <label class="rs-field">
            <span>生成温度 ({{ Number(store.ragSettings.temperature).toFixed(2) }})</span>
            <input
              v-model.number="store.ragSettings.temperature"
              type="range"
              min="0"
              max="1"
              step="0.05"
              class="rs-range"
            />
          </label>
        </div>

        <div class="rs-checks">
          <label class="rs-chk">
            <input v-model="store.ragSettings.cross_lingual_expand" type="checkbox" />
            <span>跨语种扩展检索词（自动扩展中/英/俄/德/法词）</span>
          </label>
          <label class="rs-chk">
            <input v-model="store.ragSettings.include_bilingual_evidence" type="checkbox" />
            <span>注入原语种+中文双语对照证据</span>
          </label>
          <label class="rs-chk">
            <input v-model="store.ragSettings.show_evidence_process" type="checkbox" />
            <span>先出答案再展示检索过程、片段与相似度明细</span>
          </label>
          <label class="rs-chk">
            <input v-model="store.ragSettings.show_agent_thinking" type="checkbox" />
            <span>展示智能体问题规划与思考推理过程</span>
          </label>
          <label class="rs-chk">
            <input v-model="store.ragSettings.agent_multi_round" type="checkbox" />
            <span>开启智能体缺口自省与二轮补召回</span>
          </label>
        </div>

        <div class="rs-foot">
          <span v-if="settingsSavedTip" class="rs-tip">{{ settingsSavedTip }}</span>
          <button type="button" class="btn picker-mini" @click="resetRagSettings">恢复默认</button>
          <button type="button" class="btn btn-primary picker-mini" :disabled="savingSettings" @click="persistRagSettings">
            {{ savingSettings ? '保存中...' : '保存参数设置' }}
          </button>
        </div>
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

        <span class="param-summary-chip" title="当前 RAG 检索与输出参数">
          Top-{{ store.ragSettings.top_k }} · 单篇≤{{ store.ragSettings.max_per_doc }} · 输出≤{{ store.ragSettings.max_tokens }} tok
        </span>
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
        <h3>跨语种文献研究智能体（Agentic RAG）</h3>
        <div class="agent-intro-chips">
          <span class="agent-pill">1. 问题解析规划</span>
          <span class="agent-pill">2. 跨语种并发检索</span>
          <span class="agent-pill">3. 缺口自省补召回</span>
          <span class="agent-pill">4. 长篇图表解答 → 溯源依据</span>
        </div>
        <div class="starter-list">
          <button class="btn" @click="askQuick('请对比并总结所选文档的核心主题、异同点与研究价值。')">
            对比总结核心主题
          </button>
          <button class="btn" @click="askQuick('馆藏文献中涉及了哪些关键人物、自然现象与重要事件？请分维度全面梳理。')">
            多维度全景深度梳理
          </button>
        </div>
      </div>

      <div
        v-for="(m, idx) in store.ragMessages"
        :key="m.id"
        class="rag-msg"
        :class="m.role"
      >
        <!-- Agent Planning & Thinking Process Drawer -->
        <div
          v-if="m.role === 'assistant' && store.ragSettings.show_agent_thinking && m.rag_trace?.agent_steps?.length"
          class="agent-thought-card"
          :class="{ running: isAgentThinkingActive(m) }"
        >
          <button type="button" class="agent-thought-head" @click="toggleAgent(m.id)">
            <span class="agent-thought-title">
              <span class="agent-dot" :class="{ pulse: isAgentThinkingActive(m) }" />
              <strong>
                {{
                  isAgentThinkingActive(m)
                    ? `智能体正在思考与执行（${currentAgentLabel(m)}）...`
                    : `智能体思考与规划过程 · 已完成 ${m.rag_trace.agent_steps.length} 步`
                }}
              </strong>
              <span v-if="m.rag_trace.agent_intent" class="agent-intent-tag">
                {{ m.rag_trace.agent_intent }}
              </span>
            </span>
            <span class="agent-toggle-lbl">
              {{ isAgentOpen(m.id, isAgentThinkingActive(m) || idx === store.ragMessages.length - 1) ? '收起思考 ▲' : '展开思考 ▼' }}
            </span>
          </button>

          <div
            v-if="isAgentOpen(m.id, isAgentThinkingActive(m) || idx === store.ragMessages.length - 1)"
            class="agent-steps-list"
          >
            <div v-for="(st, sIdx) in m.rag_trace.agent_steps" :key="st.step + sIdx" class="agent-step-row">
              <div class="agent-step-top">
                <span class="step-state-badge" :class="st.status">
                  {{ st.status === 'done' ? '✓ 完成' : '● 进行中' }}
                </span>
                <strong class="step-title">{{ sIdx + 1 }}. {{ st.title }}</strong>
                <span v-if="st.duration_ms != null" class="step-dur">{{ st.duration_ms }} ms</span>
              </div>
              <div v-if="st.thought" class="step-thought">{{ st.thought }}</div>
              <div v-if="st.sub_queries?.length" class="step-subqs">
                <span class="subq-lbl">规划子任务：</span>
                <span v-for="(sq, qIdx) in st.sub_queries" :key="qIdx" class="subq-chip">{{ sq }}</span>
              </div>
              <div v-if="st.badges?.length" class="step-badges">
                <span v-for="(bd, bIdx) in st.badges" :key="bIdx" class="step-mini-badge">{{ bd }}</span>
              </div>
            </div>
          </div>
        </div>

        <!-- Answer Bubble FIRST (Markdown + Tables + KaTeX) -->
        <div class="rag-bubble">
          <template v-if="m.role === 'user'">{{ m.content }}</template>
          <template v-else>
            <div v-if="m.content" class="rag-md" v-html="renderMarkdown(m.content)" />
            <span v-else class="wait-txt">
              {{
                isAgentThinkingActive(m)
                  ? '智能体正在规划研究路径与跨语种检索，随后将优先输出完整答案...'
                  : '正在生成结构化深度答案...'
              }}
            </span>
            <span v-if="store.ragSending && store.streamingRagId === m.id" class="stream-cursor" />
          </template>
        </div>

        <!-- Evidence & Citations Rendered Strictly AFTER Answer Finishes -->
        <div
          v-if="
            m.role === 'assistant' &&
            !(store.ragSending && store.streamingRagId === m.id) &&
            ((m.rag_trace && m.rag_trace.corpus_docs) || m.citations?.length)
          "
          class="evidence-box"
        >
          <div class="evidence-head" @click="toggleEvidence(m.id)">
            <span class="ev-summary">
              <template v-if="m.rag_trace?.corpus_docs">
                检索依据：扫描 {{ m.rag_trace.corpus_docs }} 篇 / {{ m.rag_trace.corpus_blocks }} 块 →
                召回 {{ m.rag_trace.selected_count ?? m.citations.length }} 条（跨 {{ m.rag_trace.unique_docs_hit ?? 0 }} 篇 · 最高相似度 {{ m.rag_trace.top_similarity ?? 0 }}% · {{ m.rag_trace.retrieval_ms ?? 0 }} ms）
              </template>
              <template v-else>
                命中 {{ m.citations.length }} 条原文依据片段
              </template>
            </span>
            <button type="button" class="ev-toggle-btn">
              {{ isEvidenceOpen(m.id, idx === store.ragMessages.length - 1) ? '收起过程与片段 ▲' : `展开过程与片段 (${m.citations?.length || 0}) ▼` }}
            </button>
          </div>

          <div v-if="isEvidenceOpen(m.id, idx === store.ragMessages.length - 1)" class="evidence-detail">
            <div v-if="hasCrossLingualTerms(m.rag_trace)" class="ev-terms-block">
              <div class="ev-sub-title">跨语种扩展检索关键词：</div>
              <div class="ev-terms-rows">
                <span v-for="(words, lang) in m.rag_trace?.cross_lingual_terms" :key="lang" class="ev-lang-chip">
                  <strong>{{ LANG_LABEL[lang] || lang }}：</strong>{{ words.join(' / ') }}
                </span>
              </div>
            </div>

            <div v-if="m.citations?.length" class="ev-snippets">
              <article
                v-for="(c, cIdx) in m.citations"
                :key="c.document_id + c.block_id + cIdx"
                class="ev-snippet-card"
              >
                <div class="ev-snip-top">
                  <div class="ev-snip-meta">
                    <span class="sim-badge" :class="simClass(c.similarity)">
                      {{ c.similarity != null ? `相似度 ${c.similarity}%` : '相关依据' }}
                    </span>
                    <span v-if="c.language_name" class="lang-mini-badge">{{ c.language_name }}</span>
                    <strong class="ev-doc-name">#{{ c.rank || cIdx + 1 }} 《{{ c.filename }}》 第 {{ c.page_number }} 页</strong>
                  </div>
                  <button
                    type="button"
                    class="ev-jump-btn"
                    @click="jumpToSource(c.document_id, c.page_index, c.block_id)"
                  >
                    定位原文 ↗
                  </button>
                </div>

                <div v-if="c.matched_terms?.length" class="ev-matched-line">
                  命中词：{{ c.matched_terms.join('、') }}
                </div>

                <div v-if="c.zh_excerpt || c.excerpt" class="ev-snip-zh">
                  {{ c.zh_excerpt || c.excerpt }}
                </div>
                <div v-if="c.orig_excerpt && c.orig_excerpt !== c.zh_excerpt" class="ev-snip-orig">
                  原文：{{ c.orig_excerpt }}
                </div>
              </article>
            </div>
          </div>
        </div>

        <div
          v-if="m.role === 'assistant' && !(store.ragSending && store.streamingRagId === m.id) && m.citations?.length"
          class="cite-list"
        >
          <button
            v-for="(c, cIdx) in m.citations"
            :key="c.document_id + c.block_id + cIdx"
            class="cite-pill"
            :title="c.excerpt"
            @click="jumpToSource(c.document_id, c.page_index, c.block_id)"
          >
            #{{ c.rank || cIdx + 1 }} {{ c.filename }} · p.{{ c.page_number }}<template v-if="c.similarity != null"> ({{ c.similarity }}%)</template>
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
import { renderMarkdown } from '@/utils/markdown'
import type { GlobalRagMessage } from '@/types/ocr'

const store = useOcrStore()
const panelW = ref(580)
const panelH = ref(700)
const posX = ref(typeof window !== 'undefined' ? Math.max(16, window.innerWidth - 604) : 400)
const posY = ref(typeof window !== 'undefined' ? Math.max(16, window.innerHeight - 724) : 80)
const fabX = ref<number | null>(null)
const fabY = ref<number | null>(null)
const isDragging = ref(false)
const pickerOpen = ref(false)
const settingsOpen = ref(false)
const savingSettings = ref(false)
const settingsSavedTip = ref('')
const evidenceExpandedMap = ref<Record<string, boolean>>({})
const agentExpandedMap = ref<Record<string, boolean>>({})
const inputText = ref('')
const msgListRef = ref<HTMLElement | null>(null)

const LANG_LABEL: Record<string, string> = {
  zh: '中文扩展',
  en: '英语',
  ru: '俄语',
  de: '德语',
  fr: '法语',
  km: '高棉语',
}

function isEvidenceOpen(msgId: string, isLatest: boolean): boolean {
  if (msgId in evidenceExpandedMap.value) {
    return evidenceExpandedMap.value[msgId]
  }
  return isLatest
}

function toggleEvidence(msgId: string) {
  const cur = evidenceExpandedMap.value[msgId]
  evidenceExpandedMap.value = {
    ...evidenceExpandedMap.value,
    [msgId]: cur === undefined ? false : !cur,
  }
}

function isAgentOpen(msgId: string, defaultOpen: boolean): boolean {
  if (msgId in agentExpandedMap.value) {
    return agentExpandedMap.value[msgId]
  }
  return defaultOpen
}

function toggleAgent(msgId: string) {
  const cur = agentExpandedMap.value[msgId]
  agentExpandedMap.value = {
    ...agentExpandedMap.value,
    [msgId]: cur === undefined ? false : !cur,
  }
}

function isAgentThinkingActive(msg: GlobalRagMessage): boolean {
  if (!(store.ragSending && store.streamingRagId === msg.id)) return false
  const steps = msg.rag_trace?.agent_steps || []
  if (!steps.length) return true
  return steps.some((s) => s.status !== 'done')
}

function currentAgentLabel(msg: GlobalRagMessage): string {
  const steps = msg.rag_trace?.agent_steps || []
  const running = [...steps].reverse().find((s) => s.status !== 'done')
  return running?.title || steps[steps.length - 1]?.title || '任务规划'
}

function hasCrossLingualTerms(trace?: { cross_lingual_terms?: Record<string, string[]> }): boolean {
  const ct = trace?.cross_lingual_terms
  return Boolean(ct && Object.keys(ct).length > 0)
}

function simClass(sim?: number): string {
  if (!sim) return 'sim-mid'
  if (sim >= 70) return 'sim-high'
  if (sim >= 40) return 'sim-mid'
  return 'sim-low'
}

async function persistRagSettings() {
  savingSettings.value = true
  settingsSavedTip.value = ''
  try {
    await store.saveRagSettings()
    settingsSavedTip.value = '参数已保存并立即生效'
    window.setTimeout(() => {
      settingsSavedTip.value = ''
    }, 2500)
  } finally {
    savingSettings.value = false
  }
}

async function resetRagSettings() {
  await store.saveRagSettings({
    top_k: 24,
    max_per_doc: 3,
    min_similarity: 0.08,
    max_tokens: 6144,
    temperature: 0.25,
    detail_level: 'comprehensive',
    cross_lingual_expand: true,
    include_bilingual_evidence: true,
    show_evidence_process: true,
    show_agent_thinking: true,
    agent_multi_round: true,
  })
  settingsSavedTip.value = '已恢复默认参数'
  window.setTimeout(() => {
    settingsSavedTip.value = ''
  }, 2000)
}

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
    panelW.value = 580
    panelH.value = 700
  } else {
    panelW.value = Math.min(980, window.innerWidth - 40)
    panelH.value = Math.min(820, window.innerHeight - 72)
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
  max-width: 96%;
  padding: 12px 15px;
  border-radius: 12px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  word-break: break-word;
}
.rag-msg.user .rag-bubble {
  max-width: 88%;
  background: var(--c-accent);
  border-color: var(--c-accent);
  color: #fff;
  white-space: pre-wrap;
}

.agent-head-badge {
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--c-accent-soft);
  color: var(--c-accent);
  border: 1px solid var(--c-accent-line);
}
.agent-intro-chips {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 6px;
  margin-bottom: 10px;
}
.agent-pill {
  font-size: 11.5px;
  padding: 3px 9px;
  border-radius: 999px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  color: var(--c-text-muted);
}

.agent-thought-card {
  width: 96%;
  border-radius: 10px;
  border: 1px solid var(--c-border);
  background: var(--c-panel-subtle, #f8fafc);
  overflow: hidden;
}
.agent-thought-card.running {
  border-color: var(--c-accent-line);
  box-shadow: 0 0 0 2px var(--c-accent-soft);
}
.agent-thought-head {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 12px;
  background: transparent;
  border: none;
  cursor: pointer;
  color: var(--c-text);
  font-size: 12px;
  text-align: left;
}
.agent-thought-title {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
  min-width: 0;
}
.agent-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #10b981;
  flex-shrink: 0;
}
.agent-dot.pulse {
  background: var(--c-accent);
  animation: pulseAgent 1.1s ease-in-out infinite;
}
@keyframes pulseAgent {
  0%, 100% { transform: scale(1); opacity: 1; }
  50% { transform: scale(1.4); opacity: 0.55; }
}
.agent-intent-tag {
  font-size: 11px;
  padding: 1px 7px;
  border-radius: 999px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  color: var(--c-text-muted);
}
.agent-toggle-lbl {
  font-size: 11.5px;
  color: var(--c-accent);
  white-space: nowrap;
}
.agent-steps-list {
  padding: 8px 12px 10px;
  border-top: 1px dashed var(--c-border);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.agent-step-row {
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  border-radius: 8px;
  padding: 7px 10px;
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.agent-step-top {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
}
.step-state-badge {
  font-size: 10.5px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 4px;
}
.step-state-badge.done {
  background: rgba(16, 185, 129, 0.14);
  color: #047857;
}
.step-state-badge.running {
  background: var(--c-accent-soft);
  color: var(--c-accent);
}
.step-title {
  font-size: 12px;
  color: var(--c-text);
}
.step-dur {
  margin-left: auto;
  font-size: 11px;
  color: var(--c-text-muted);
}
.step-thought {
  font-size: 12px;
  line-height: 1.5;
  color: var(--c-text-muted);
  white-space: pre-wrap;
}
.step-subqs,
.step-badges {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
}
.subq-lbl {
  font-size: 11px;
  color: var(--c-text-muted);
}
.subq-chip {
  font-size: 11px;
  padding: 2px 7px;
  border-radius: 6px;
  background: var(--c-accent-soft);
  color: var(--c-accent);
  border: 1px solid var(--c-accent-line);
}
.step-mini-badge {
  font-size: 10.5px;
  padding: 1px 7px;
  border-radius: 999px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  color: var(--c-text-muted);
}

/* Rendered Markdown inside Assistant RAG Answer */
.rag-md {
  font-size: 13.5px;
  line-height: 1.68;
  color: var(--c-text);
}
.rag-md :deep(.md-h) {
  margin: 14px 0 8px;
  font-weight: 700;
  color: var(--c-text);
  line-height: 1.35;
}
.rag-md :deep(.md-h1) {
  font-size: 17px;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--c-border);
  margin-top: 2px;
}
.rag-md :deep(.md-h2) {
  font-size: 15.5px;
  padding-left: 8px;
  border-left: 3px solid var(--c-accent);
}
.rag-md :deep(.md-h3) {
  font-size: 14px;
  color: var(--c-accent);
}
.rag-md :deep(.md-h4) {
  font-size: 13.5px;
}
.rag-md :deep(.md-p) {
  margin: 6px 0;
}
.rag-md :deep(strong) {
  font-weight: 700;
  color: var(--c-text);
}
.rag-md :deep(.md-hr) {
  border: none;
  border-top: 1px solid var(--c-border);
  margin: 12px 0;
}
.rag-md :deep(.md-quote) {
  margin: 8px 0;
  padding: 7px 12px;
  border-left: 3px solid var(--c-accent);
  background: var(--c-panel);
  border-radius: 0 8px 8px 0;
  color: var(--c-text-muted);
  font-size: 12.8px;
  line-height: 1.6;
}
.rag-md :deep(.md-list) {
  margin: 6px 0 8px;
  padding-left: 20px;
}
.rag-md :deep(.md-list li) {
  margin: 4px 0;
}
.rag-md :deep(.md-li-sub) {
  margin-left: 14px;
}
.rag-md :deep(.md-sub-line) {
  margin-top: 3px;
  padding-left: 8px;
  color: var(--c-text-muted);
  font-size: 12.8px;
}
.rag-md :deep(.md-table-wrap) {
  width: 100%;
  overflow-x: auto;
  margin: 10px 0;
  border: 1px solid var(--c-border);
  border-radius: 8px;
  background: var(--c-panel);
}
.rag-md :deep(.md-table) {
  width: 100%;
  border-collapse: collapse;
  font-size: 12.5px;
  line-height: 1.5;
}
.rag-md :deep(.md-table th),
.rag-md :deep(.md-table td) {
  padding: 7px 10px;
  border-bottom: 1px solid var(--c-border);
  border-right: 1px solid var(--c-border);
  vertical-align: top;
}
.rag-md :deep(.md-table th:last-child),
.rag-md :deep(.md-table td:last-child) {
  border-right: none;
}
.rag-md :deep(.md-table tbody tr:last-child td) {
  border-bottom: none;
}
.rag-md :deep(.md-table thead th) {
  background: var(--c-panel-subtle, #f1f5f9);
  font-weight: 600;
  color: var(--c-text);
  white-space: nowrap;
}
.rag-md :deep(.md-table tbody tr:nth-child(even)) {
  background: rgba(148, 163, 184, 0.05);
}
.rag-md :deep(.md-inline-code) {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
  padding: 1px 5px;
  border-radius: 4px;
  background: rgba(148, 163, 184, 0.16);
}
.rag-md :deep(.md-pre) {
  margin: 8px 0;
  padding: 10px 12px;
  border-radius: 8px;
  background: #0f172a;
  color: #e2e8f0;
  overflow-x: auto;
  font-size: 12px;
}
.rag-md :deep(.md-cite-chip) {
  display: inline-block;
  font-size: 11.5px;
  padding: 1px 6px;
  margin: 0 2px;
  border-radius: 5px;
  background: var(--c-accent-soft);
  color: var(--c-accent);
  border: 1px solid var(--c-accent-line);
  font-weight: 500;
}
.rag-md :deep(.md-link) {
  color: var(--c-accent);
  text-decoration: underline;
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

.param-summary-chip {
  font-size: 11.5px;
  color: var(--c-text-muted);
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  border-radius: 999px;
  padding: 4px 10px;
  white-space: nowrap;
}

.rag-settings-panel {
  padding: 12px 14px;
  border-bottom: 1px solid var(--c-border);
  background: var(--c-panel-subtle, #f8fafc);
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 310px;
  overflow-y: auto;
}
.rs-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px 14px;
}
.rs-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--c-text);
}
.rs-field label {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-weight: 500;
  color: var(--c-text-muted);
}
.rs-field label strong {
  color: var(--c-accent);
  font-weight: 600;
}
.rs-select {
  width: 100%;
  padding: 5px 8px;
  font-size: 12.5px;
  border-radius: 7px;
  border: 1px solid var(--c-border);
  background: var(--c-panel);
  color: var(--c-text);
}
.rs-range {
  width: 100%;
  accent-color: var(--c-accent);
  cursor: pointer;
}
.rs-checks {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 16px;
}
.rs-chk {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--c-text);
  cursor: pointer;
}
.rs-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  padding-top: 6px;
  border-top: 1px dashed var(--c-border);
}
.rs-tip {
  font-size: 11.5px;
  color: var(--c-text-muted);
}

.evidence-box {
  width: 96%;
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px dashed var(--c-border);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.evidence-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}
.ev-summary {
  font-size: 11.5px;
  color: var(--c-text-muted);
}
.ev-toggle-btn {
  padding: 3px 9px;
  font-size: 11.5px;
  border-radius: 6px;
  border: 1px solid var(--c-border);
  background: var(--c-panel);
  color: var(--c-accent);
  cursor: pointer;
  font-weight: 500;
}
.ev-toggle-btn:hover {
  background: var(--c-accent-soft);
  border-color: var(--c-accent-line);
}
.evidence-detail {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.ev-terms-block {
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  border-radius: 8px;
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.ev-sub-title {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--c-text-muted);
}
.ev-terms-rows {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.ev-lang-chip {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  color: var(--c-text);
}
.ev-snippets {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 320px;
  overflow-y: auto;
  padding-right: 2px;
}
.ev-snippet-card {
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  border-radius: 8px;
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.ev-snip-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}
.ev-snip-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  min-width: 0;
  flex: 1;
}
.sim-badge {
  font-size: 11px;
  font-weight: 600;
  padding: 1px 7px;
  border-radius: 999px;
  white-space: nowrap;
}
.sim-high {
  background: rgba(16, 185, 129, 0.14);
  color: #047857;
  border: 1px solid rgba(16, 185, 129, 0.35);
}
.sim-mid {
  background: rgba(59, 130, 246, 0.12);
  color: #1d4ed8;
  border: 1px solid rgba(59, 130, 246, 0.3);
}
.sim-low {
  background: rgba(107, 114, 128, 0.12);
  color: #4b5563;
  border: 1px solid rgba(107, 114, 128, 0.25);
}
.lang-mini-badge {
  font-size: 10.5px;
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  color: var(--c-text-muted);
  white-space: nowrap;
}
.ev-doc-name {
  font-size: 12px;
  font-weight: 600;
  color: var(--c-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 280px;
}
.ev-jump-btn {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 6px;
  border: 1px solid var(--c-accent-line);
  background: var(--c-accent-soft);
  color: var(--c-accent);
  cursor: pointer;
  white-space: nowrap;
}
.ev-jump-btn:hover {
  background: var(--c-accent);
  color: #fff;
}
.ev-matched-line {
  font-size: 11px;
  color: var(--c-text-muted);
}
.ev-snip-zh {
  font-size: 12px;
  line-height: 1.5;
  color: var(--c-text);
}
.ev-snip-orig {
  font-size: 11.5px;
  line-height: 1.45;
  color: var(--c-text-muted);
  padding-top: 3px;
  border-top: 1px dotted var(--c-border);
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
  .rag-settings-panel {
    padding: 10px 12px;
    max-height: 240px;
  }
  .rs-grid {
    grid-template-columns: 1fr;
    gap: 8px;
  }
  .ev-doc-name {
    max-width: 170px;
  }
  .agent-thought-card,
  .rag-bubble,
  .evidence-box {
    width: 100%;
    max-width: 100%;
  }
  .agent-head-badge {
    display: none;
  }
  .rag-msgs {
    padding: 12px;
  }
  .rag-input-bar {
    padding: 10px 12px calc(10px + env(safe-area-inset-bottom));
  }
}
</style>
