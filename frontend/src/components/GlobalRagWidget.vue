<template>
  <!-- Draggable Floating Launcher Button -->
  <button
    v-if="!store.ragOpen"
    class="rag-fab"
    :style="fabPosStyle"
    title="点击打开或拖拽移动全局 RAG 智能体问答悬浮窗"
    @mousedown="onFabMouseDown"
  >
    <Icon name="sparkles" :size="20" />
    <span>智能体库问答</span>
  </button>

  <!-- Freely Draggable & Resizable Floating ChatGPT-Style Agent Panel -->
  <section
    v-else
    class="rag-float"
    :style="{
      left: `${posX}px`,
      top: `${posY}px`,
      width: `${panelW}px`,
      height: `${panelH}px`,
    }"
    @dragover.prevent="dragOverDrop = true"
    @dragleave.prevent="dragOverDrop = false"
    @drop.prevent="onDropFiles"
    @touchstart.passive="onPanelTouchStart"
    @touchend="onPanelTouchEnd"
  >
    <!-- 8-Direction Free Edge & Corner Resize Handles -->
    <div
      v-for="h in resizeHandles"
      :key="h.dir"
      :class="['resize-handle', `resize-${h.dir}`]"
      title="拖动边框或四角自定义窗口大小"
      @mousedown.prevent.stop="startResize(h.dir, $event)"
    />

    <!-- Top Header -->
    <header class="rag-head" :class="{ dragging: isDragging }" @mousedown.prevent="startDragPanel">
      <div class="head-left">
        <button
          type="button"
          class="icon-btn"
          :class="{ on: sidebarShown }"
          title="展开/收起对话历史列表"
          @mousedown.stop
          @click="sidebarShown = !sidebarShown"
        >
          <Icon name="menu" :size="17" />
        </button>
        <Icon name="sparkles" :size="18" class="head-ico" />
        <h3>文澜智析 · 智能体图书馆问答</h3>
        <span class="agent-head-badge">Chat Agent</span>
      </div>
      <div class="head-actions" @mousedown.stop>
        <button
          type="button"
          class="btn picker-mini"
          title="开启新对话"
          @click="startNewChat"
        >
          <Icon name="plus" :size="14" />
          <span class="hide-sm">新对话</span>
        </button>

        <div class="export-wrap">
          <button
            type="button"
            class="btn picker-mini"
            :disabled="!store.ragMessages.length"
            title="导出当前对话问答记录"
            @click="exportMenuOpen = !exportMenuOpen"
          >
            <Icon name="download" :size="14" />
            <span class="hide-sm">导出</span>
          </button>
          <div v-if="exportMenuOpen" class="export-menu">
            <button type="button" @click="doExport('md')">导出 Markdown (.md)</button>
            <button type="button" @click="doExport('html')">导出 排版报告 (.html)</button>
            <button type="button" @click="doExport('json')">导出 原始数据 (.json)</button>
          </div>
        </div>

        <button
          class="icon-btn"
          :class="{ on: settingsOpen }"
          title="RAG 检索、记忆、图谱与大模型参数设置"
          @click="settingsOpen = !settingsOpen"
        >
          <Icon name="sliders" :size="17" />
        </button>
        <button class="icon-btn hide-sm" :title="expanded ? '恢复标准大小' : '放大窗口'" @click="toggleExpand">
          <Icon :name="expanded ? 'shrink' : 'expand'" :size="17" />
        </button>
        <button class="icon-btn" title="收起" @click="store.ragOpen = false">
          <Icon name="close" :size="18" />
        </button>
      </div>
    </header>

    <!-- Main Body: Collapsible Sessions Sidebar + Chat Column -->
    <div class="rag-body" :class="{ 'drop-active': dragOverDrop }">
      <!-- Mobile Drawer Backdrop Scrim -->
      <div v-if="sidebarShown" class="rag-sb-scrim" @click="sidebarShown = false" />

      <!-- Left ChatGPT-Style Conversation Sidebar -->
      <aside v-if="sidebarShown" class="rag-sidebar">
        <div class="sb-top">
          <button type="button" class="btn btn-primary sb-new-btn" @click="startNewChat">
            <Icon name="plus" :size="15" />
            <span>新建对话</span>
          </button>
        </div>
        <div class="sb-list">
          <div v-if="!store.ragSessions.length" class="sb-empty">暂无历史对话，发一条提问即自动建档</div>
          <div
            v-for="s in store.ragSessions"
            :key="s.id"
            class="sb-item"
            :class="{ active: s.id === store.activeRagSessionId }"
            @click="pickSession(s.id)"
          >
            <template v-if="editingSessionId === s.id">
              <input
                v-model="editingSessionTitle"
                class="input sb-rename-input"
                @click.stop
                @keydown.enter.prevent="commitRename(s.id)"
                @keydown.esc.prevent="editingSessionId = ''"
                @blur="commitRename(s.id)"
              />
            </template>
            <template v-else>
              <div class="sb-item-row">
                <Icon name="chat" :size="13" class="sb-ico" />
                <span class="sb-title" :title="s.title">{{ s.title || '新对话' }}</span>
                <div class="sb-item-acts" @click.stop>
                  <button type="button" class="sb-act-btn" title="重命名" @click="beginRename(s.id, s.title)">
                    <Icon name="edit" :size="12" />
                  </button>
                  <button type="button" class="sb-act-btn danger" title="删除对话" @click="store.deleteRagSession(s.id)">
                    <Icon name="trash" :size="12" />
                  </button>
                </div>
              </div>
              <div class="sb-meta">
                <span>{{ s.message_count || 0 }} 条消息</span>
                <span>{{ formatShortTime(s.updated_at) }}</span>
              </div>
            </template>
          </div>
        </div>
      </aside>

      <!-- Right Chat Workspace -->
      <div class="rag-main">
        <!-- Model, Scope, Memory & Settings Controls -->
        <div class="rag-controls">
          <div class="ctrl-row">
            <select
              v-if="store.isAdmin"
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

            <button
              type="button"
              class="btn ctrl-btn mem-pill"
              :class="{ 'mem-on': store.ragSettings.enable_memory }"
              title="切换多轮对话上下文记忆开关（开启后能结合前文连续追问）"
              @click="toggleMemoryQuick"
            >
              <span>{{ store.ragSettings.enable_memory ? `记忆开启 (${store.ragSettings.memory_turns}轮)` : '无记忆模式' }}</span>
            </button>

            <button class="btn ctrl-btn" :class="{ 'btn-primary': settingsOpen }" @click="settingsOpen = !settingsOpen">
              {{ settingsOpen ? '收起参数' : '参数设置' }}
            </button>
            <button v-if="store.isAdmin" class="btn ctrl-btn hide-sm" title="新增或诊断 API" @click="openApiSettings">
              API
            </button>
          </div>

          <!-- Inline RAG, Memory, Image & KG Settings Panel -->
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
                <span>知识图谱展示策略</span>
                <select v-model="store.ragSettings.kg_mode" class="select rs-select">
                  <option value="auto">智能体按问题自动判断（推荐）</option>
                  <option value="always">每次均生成力导向知识图谱</option>
                  <option value="off">关闭知识图谱</option>
                </select>
              </label>

              <label class="rs-field">
                <span>真实地图展示策略</span>
                <select v-model="store.ragSettings.map_mode" class="select rs-select">
                  <option value="auto">智能体按地名自动定位（推荐）</option>
                  <option value="always">每次均尝试定位渲染地图</option>
                  <option value="off">关闭地图展示</option>
                </select>
              </label>

              <label class="rs-field">
                <span>对话记忆轮数</span>
                <select v-model.number="store.ragSettings.memory_turns" class="select rs-select">
                  <option :value="2">近 2 轮</option>
                  <option :value="4">近 4 轮</option>
                  <option :value="6">近 6 轮（推荐）</option>
                  <option :value="10">近 10 轮</option>
                  <option :value="16">近 16 轮</option>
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
                <input v-model="store.ragSettings.enable_memory" type="checkbox" />
                <span>开启对话记忆（关联前文连续问答）</span>
              </label>
              <label class="rs-chk">
                <input v-model="store.ragSettings.include_images" type="checkbox" />
                <span>检索并渲染馆藏图片与插图</span>
              </label>
              <label class="rs-chk">
                <input v-model="store.ragSettings.use_graph_rag" type="checkbox" />
                <span>开启 GraphRAG（多跳本体知识图谱联合检索）</span>
              </label>
              <label class="rs-chk">
                <input v-model="store.ragSettings.cross_lingual_expand" type="checkbox" />
                <span>跨语种扩展检索词（中/英/俄/德/法）</span>
              </label>
              <label class="rs-chk">
                <input v-model="store.ragSettings.include_bilingual_evidence" type="checkbox" />
                <span>注入原语种+中文双语对照证据</span>
              </label>
              <label class="rs-chk">
                <input v-model="store.ragSettings.show_agent_thinking" type="checkbox" />
                <span>展示智能体问题规划与思考过程</span>
              </label>
              <label class="rs-chk">
                <input v-model="store.ragSettings.agent_multi_round" type="checkbox" />
                <span>开启缺口自省与二轮补召回</span>
              </label>
              <label class="rs-chk">
                <input v-model="store.ragSettings.show_evidence_process" type="checkbox" />
                <span>先出答案再展示检索过程与相似度明细</span>
              </label>
            </div>

            <div class="rs-foot">
              <span v-if="settingsSavedTip" class="rs-tip">{{ settingsSavedTip }}</span>
              <button type="button" class="btn picker-mini" @click="resetRagSettings">恢复默认</button>
              <button type="button" class="btn btn-primary picker-mini" :disabled="savingSettings" @click="persistRagSettings">
                {{ savingSettings ? '保存中...' : '保存参数设置' }}
              </button>
              <button type="button" class="btn picker-mini" @click="settingsOpen = false">收起</button>
            </div>
          </div>

          <div class="scope-row">
            <div class="seg">
              <button :class="{ on: store.ragScopeMode === 'all' }" @click="store.ragScopeMode = 'all'">
                全部库文档
              </button>
              <button
                v-if="store.activeDocument"
                :class="{ on: store.ragScopeMode === 'current' }"
                @click="store.ragScopeMode = 'current'"
              >
                当前文档
              </button>
              <button :class="{ on: store.ragScopeMode === 'selected' }" @click="openDocPicker">
                自选多篇（{{ store.ragSelectedDocIds.length }}）
              </button>
            </div>

            <button v-if="store.ragScopeMode === 'selected'" class="btn ctrl-btn" @click="pickerOpen = !pickerOpen">
              {{ pickerOpen ? '完成选择' : '勾选文档' }}
            </button>

            <span class="param-summary-chip">
              Top-{{ store.ragSettings.top_k }} · {{ store.ragSettings.include_images ? '图文检索' : '纯文本' }} · 图谱:{{ KG_MODE_LBL[store.ragSettings.kg_mode] || '自动' }}
            </span>
          </div>

          <!-- Multi-document RAG Checklist Picker -->
          <div v-if="store.ragScopeMode === 'selected' && pickerOpen" class="doc-picker">
            <div class="picker-bar">
              <button class="btn picker-mini" @click="selectAllCompleted">全选</button>
              <button class="btn picker-mini" @click="store.ragSelectedDocIds = []">清空</button>
              <button class="btn btn-primary picker-mini picker-done" @click="pickerOpen = false">完成</button>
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

        <!-- ChatGPT-Style Interactive Conversation Feed -->
        <div ref="msgListRef" class="rag-msgs" @click="onFeedClick">
          <div v-if="!store.ragMessages.length" class="rag-empty">
            <div class="empty-avatar">
              <Icon name="sparkles" :size="26" />
            </div>
            <h3>文澜智析 · 多语种文献研究智能体</h3>
            <p class="empty-sub">支持上传图片/文档比对、多轮上下文记忆、馆藏插图检索与按需力导向知识图谱</p>
            <div class="agent-intro-chips">
              <span class="agent-pill">多会话切换与导出</span>
              <span class="agent-pill">支持图片/PDF/Word附件提问</span>
              <span class="agent-pill">Markdown 表格与图文混排</span>
              <span class="agent-pill">智能体思考 → 答案 → 依据 &amp; 图谱</span>
            </div>
            <div class="starter-list">
              <button class="btn" @click="askQuick('请结合馆藏跨语种文献，分析其中自然现象与文化意象的关联，附对比表格与知识图谱。')">
                自然现象与跨文化图谱分析
              </button>
              <button class="btn" @click="askQuick('检索馆藏文献中带插图的典型篇目，梳理主要人物与故事脉络。')">
                检索文献插图与人物脉络
              </button>
            </div>
          </div>

          <div
            v-for="(m, idx) in store.ragMessages"
            :key="m.id"
            class="rag-msg"
            :class="m.role"
          >
            <!-- User ChatGPT Bubble -->
            <template v-if="m.role === 'user'">
              <div class="user-bubble-wrap">
                <div class="msg-meta-row user-meta">
                  <span>{{ formatShortTime(m.created_at) }}</span>
                  <span class="role-lbl">我</span>
                </div>
                <div class="rag-bubble user-bubble">
                  <div v-if="m.attachments?.length" class="msg-att-grid">
                    <template v-for="att in m.attachments" :key="att.id">
                      <img
                        v-if="att.kind === 'image'"
                        :src="att.url"
                        :alt="att.filename"
                        class="msg-att-img"
                        @click="openLightbox(att.url, att.filename)"
                      />
                      <span v-else class="msg-att-doc">
                        <Icon name="file" :size="13" />
                        {{ att.filename }}
                        <template v-if="att.char_count">({{ att.char_count }}字)</template>
                      </span>
                    </template>
                  </div>
                  <div class="user-txt">{{ m.content }}</div>
                </div>
              </div>
            </template>

            <!-- Assistant ChatGPT-Style Agent Response Bubble -->
            <template v-else>
              <div class="asst-row">
                <div class="asst-avatar" title="文澜智析智能体">
                  <Icon name="sparkles" :size="15" />
                </div>
                <div class="asst-col">
                  <div class="msg-meta-row">
                    <strong class="role-lbl">文澜智析 Agent</strong>
                    <span v-if="m.model_label" class="meta-chip">{{ m.model_label }}</span>
                    <span v-if="m.rag_trace?.memory_used_turns" class="meta-chip mem">
                      已串联 {{ m.rag_trace.memory_used_turns }} 轮记忆
                    </span>
                    <span class="meta-time">{{ formatShortTime(m.created_at) }}</span>
                    <button
                      v-if="m.content"
                      type="button"
                      class="msg-act-btn"
                      title="复制回答 Markdown"
                      @click="copyAnswer(m.id, m.content)"
                    >
                      <Icon :name="copiedId === m.id ? 'check' : 'copy'" :size="13" />
                      <span>{{ copiedId === m.id ? '已复制' : '复制' }}</span>
                    </button>
                  </div>

                  <!-- 1. Agent Thinking & Planning Drawer -->
                  <div
                    v-if="store.ragSettings.show_agent_thinking && m.rag_trace?.agent_steps?.length"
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

                  <!-- 2. Answer Bubble FIRST (Markdown + Tables + Inline Images + KaTeX) -->
                  <div class="rag-bubble asst-bubble">
                    <div v-if="m.content" class="rag-md" v-html="renderMarkdown(m.content)" />
                    <span v-else class="wait-txt">
                      {{
                        isAgentThinkingActive(m)
                          ? '智能体正在规划研究路径与跨语种图文检索，随后将优先输出完整答案...'
                          : '正在生成结构化深度答案...'
                      }}
                    </span>
                    <span v-if="store.ragSending && store.streamingRagId === m.id" class="stream-cursor" />
                  </div>

                  <!-- 3. Conditional Force-Directed Knowledge Graph (After Answer, Only When Suitable) -->
                  <ForceKnowledgeGraph
                    v-if="!(store.ragSending && store.streamingRagId === m.id) && m.rag_trace?.knowledge_graph?.nodes?.length"
                    :graph="m.rag_trace.knowledge_graph"
                    :ontology="store.libraryOntology"
                    @jump="onGeoJump"
                    @ask-agent="onGeoAskAgent"
                  />

                  <!-- 3b. Interactive Real Map (Gaode / OSM Tiles) when places/routes are grounded -->
                  <GeoMapCard
                    v-if="!(store.ragSending && store.streamingRagId === m.id) && m.rag_trace?.geo_map?.points?.length"
                    :map-data="m.rag_trace.geo_map"
                    @jump="onGeoJump"
                    @ask-agent="onGeoAskAgent"
                  />

                  <!-- 4. Retrieved Literature Figures & Page Images Gallery (After Answer) -->
                  <div
                    v-if="!(store.ragSending && store.streamingRagId === m.id) && m.rag_trace?.images?.length"
                    class="rag-img-gallery"
                  >
                    <div class="gallery-head">
                      <strong>检索到的馆藏插图与原页图像（{{ m.rag_trace.images.length }} 张）</strong>
                      <span class="gallery-tip">点击图片放大查看，或定位原文页面</span>
                    </div>
                    <div class="gallery-grid">
                      <figure v-for="im in m.rag_trace.images" :key="im.url + im.rank" class="gallery-card">
                        <div class="gallery-thumb-wrap" @click="openLightbox(im.url, im.caption, im)">
                          <img :src="im.url" :alt="im.caption" loading="lazy" class="gallery-thumb" />
                          <span class="gallery-kind-tag">{{ im.kind === 'figure' ? '插图' : '原页' }}</span>
                        </div>
                        <figcaption class="gallery-cap">
                          <div class="gallery-doc" :title="im.filename">#{{ im.rank }} 《{{ im.filename }}》 p.{{ im.page_number }}</div>
                          <div class="gallery-txt">{{ im.caption }}</div>
                          <button
                            type="button"
                            class="ev-jump-btn"
                            @click="jumpToSource(im.document_id, im.page_index, im.block_id)"
                          >
                            定位原文 ↗
                          </button>
                        </figcaption>
                      </figure>
                    </div>
                  </div>

                  <!-- 5. Evidence & Citations Rendered Strictly AFTER Answer Finishes -->
                  <div
                    v-if="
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
                        {{ isEvidenceOpen(m.id, idx === store.ragMessages.length - 1) ? '收起依据与片段 ▲' : `展开依据与片段 (${m.citations?.length || 0}) ▼` }}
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
                    v-if="!(store.ragSending && store.streamingRagId === m.id) && m.citations?.length"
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
            </template>
          </div>
        </div>

        <!-- ChatGPT-Style Multi-Modal Composer -->
        <div class="composer-wrap">
          <div v-if="stagedAttachments.length || uploadingAtt" class="staged-atts">
            <div v-for="att in stagedAttachments" :key="att.id" class="staged-chip">
              <img
                v-if="att.kind === 'image'"
                :src="att.url"
                :alt="att.filename"
                class="staged-thumb"
                @click="openLightbox(att.url, att.filename)"
              />
              <Icon v-else name="file" :size="15" />
              <div class="staged-info">
                <span class="staged-name">{{ att.filename }}</span>
                <span class="staged-sub">
                  {{ att.char_count ? `已识别 ${att.char_count} 字` : att.kind === 'image' ? '图片就绪' : '已解析' }}
                </span>
              </div>
              <button type="button" class="staged-rm" title="移除附件" @click="removeStagedAtt(att.id)">×</button>
            </div>
            <div v-if="uploadingAtt" class="staged-chip loading">正在识别提取上传附件内容...</div>
          </div>

          <form class="rag-input-bar" @submit.prevent="submitRag">
            <input
              ref="attInputRef"
              type="file"
              multiple
              accept="image/*,.pdf,.docx,.doc,.txt,.md,.csv,.json"
              style="display: none"
              @change="onPickAttachments"
            />
            <button
              type="button"
              class="btn att-btn"
              :disabled="uploadingAtt || store.ragSending"
              title="上传图片或 PDF/Word/TXT 文档一并提问（也支持拖拽或 Ctrl+V 粘贴图片）"
              @click="attInputRef?.click()"
            >
              <Icon name="plus" :size="17" />
            </button>
            <textarea
              v-model="inputText"
              rows="1"
              class="input rag-textarea"
              placeholder="输入问题，或粘贴/上传图片与文档结合馆藏智能体问答（Enter 发送，Shift+Enter 换行）..."
              :disabled="store.ragSending"
              @keydown.enter.exact.prevent="submitRag"
              @paste="onPasteFiles"
            />
            <button
              type="submit"
              class="btn btn-primary send-btn"
              :disabled="store.ragSending || uploadingAtt || (!inputText.trim() && !stagedAttachments.length)"
            >
              <Icon name="send" :size="16" />
              <span class="hide-sm">发送</span>
            </button>
          </form>
        </div>
      </div>
    </div>

    <!-- Image Lightbox Overlay -->
    <div v-if="lightboxUrl" class="lightbox-mask" @click="lightboxUrl = ''">
      <div class="lightbox-card" @click.stop>
        <div class="lightbox-top">
          <span class="lightbox-cap">{{ lightboxCaption }}</span>
          <div class="lightbox-acts">
            <button
              v-if="lightboxImgMeta"
              type="button"
              class="btn btn-primary picker-mini"
              @click="jumpFromLightbox"
            >
              定位原文献第 {{ lightboxImgMeta.page_number }} 页 ↗
            </button>
            <button type="button" class="icon-btn" @click="lightboxUrl = ''">
              <Icon name="close" :size="18" />
            </button>
          </div>
        </div>
        <img :src="lightboxUrl" :alt="lightboxCaption" class="lightbox-img" />
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import Icon from './Icon.vue'
import ForceKnowledgeGraph from './ForceKnowledgeGraph.vue'
import GeoMapCard from './GeoMapCard.vue'
import { useOcrStore } from '@/stores/ocrStore'
import { renderMarkdown } from '@/utils/markdown'
import { exportRagConversation } from '@/utils/ragExport'
import type { GlobalRagMessage, RagAttachment, RagRetrievedImage } from '@/types/ocr'

const store = useOcrStore()
const defaultW = typeof window !== 'undefined' ? Math.min(920, Math.max(640, window.innerWidth - 60)) : 880
const defaultH = typeof window !== 'undefined' ? Math.min(760, Math.max(580, window.innerHeight - 80)) : 720
const panelW = ref(defaultW)
const panelH = ref(defaultH)
const posX = ref(typeof window !== 'undefined' ? Math.max(16, Math.round((window.innerWidth - defaultW) / 2)) : 120)
const posY = ref(typeof window !== 'undefined' ? Math.max(16, Math.round((window.innerHeight - defaultH) / 2)) : 50)
const fabX = ref<number | null>(null)
const fabY = ref<number | null>(null)
const isDragging = ref(false)
const sidebarShown = ref(typeof window !== 'undefined' ? window.innerWidth >= 900 : true)
const pickerOpen = ref(false)
const settingsOpen = ref(false)
const exportMenuOpen = ref(false)
const savingSettings = ref(false)
const settingsSavedTip = ref('')
const evidenceExpandedMap = ref<Record<string, boolean>>({})
const agentExpandedMap = ref<Record<string, boolean>>({})
const inputText = ref('')
const msgListRef = ref<HTMLElement | null>(null)
const attInputRef = ref<HTMLInputElement | null>(null)
const stagedAttachments = ref<RagAttachment[]>([])
const uploadingAtt = ref(false)
const dragOverDrop = ref(false)
const copiedId = ref('')
const editingSessionId = ref('')
const editingSessionTitle = ref('')
const lightboxUrl = ref('')
const lightboxCaption = ref('')
const lightboxImgMeta = ref<RagRetrievedImage | null>(null)

const LANG_LABEL: Record<string, string> = {
  zh: '中文扩展',
  en: '英语',
  ru: '俄语',
  de: '德语',
  fr: '法语',
  km: '高棉语',
}

const KG_MODE_LBL: Record<string, string> = {
  auto: '按需',
  always: '开启',
  off: '关闭',
}

function formatShortTime(iso?: string): string {
  if (!iso) return ''
  try {
    const d = new Date(iso)
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  } catch {
    return ''
  }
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

async function toggleMemoryQuick() {
  await store.saveRagSettings({ enable_memory: !store.ragSettings.enable_memory })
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
    enable_memory: true,
    memory_turns: 6,
    include_images: true,
    use_graph_rag: true,
    kg_mode: 'auto',
    map_mode: 'auto',
  })
  settingsSavedTip.value = '已恢复默认参数'
  window.setTimeout(() => {
    settingsSavedTip.value = ''
  }, 2000)
}

async function startNewChat() {
  await store.createNewRagSession()
  if (window.innerWidth < 768) sidebarShown.value = false
}

async function pickSession(sessionId: string) {
  await store.selectRagSession(sessionId)
  if (window.innerWidth < 768) sidebarShown.value = false
}

function beginRename(id: string, title: string) {
  editingSessionId.value = id
  editingSessionTitle.value = title || ''
}

async function commitRename(id: string) {
  const next = editingSessionTitle.value.trim()
  editingSessionId.value = ''
  if (next) {
    await store.renameRagSession(id, next)
  }
}

function doExport(fmt: 'md' | 'html' | 'json') {
  exportMenuOpen.value = false
  const cur = store.ragSessions.find((s) => s.id === store.activeRagSessionId)
  exportRagConversation(fmt, cur?.title || '文澜智析智能体问答记录', store.ragMessages)
}

function onGeoJump(payload: { document_id: string; page_index: number; block_id: string }) {
  void jumpToSource(payload.document_id, payload.page_index, payload.block_id)
}

function onGeoAskAgent(prompt: string) {
  void store.sendGlobalRag(prompt)
}

async function copyAnswer(id: string, txt: string) {
  try {
    await navigator.clipboard.writeText(txt)
    copiedId.value = id
    window.setTimeout(() => {
      if (copiedId.value === id) copiedId.value = ''
    }, 2000)
  } catch {
    // ignore clipboard restrictions
  }
}

async function handleAttachmentFiles(files: File[]) {
  if (!files.length) return
  uploadingAtt.value = true
  try {
    const uploaded = await store.uploadRagAttachments(files)
    stagedAttachments.value = [...stagedAttachments.value, ...uploaded]
  } catch (err: any) {
    store.showError(err?.message || '上传附件解析失败')
  } finally {
    uploadingAtt.value = false
  }
}

function onPickAttachments(ev: Event) {
  const input = ev.target as HTMLInputElement
  const files = input.files ? Array.from(input.files) : []
  input.value = ''
  void handleAttachmentFiles(files)
}

function onDropFiles(ev: DragEvent) {
  dragOverDrop.value = false
  const files = ev.dataTransfer?.files ? Array.from(ev.dataTransfer.files) : []
  void handleAttachmentFiles(files)
}

function onPasteFiles(ev: ClipboardEvent) {
  const items = ev.clipboardData?.items ? Array.from(ev.clipboardData.items) : []
  const files: File[] = []
  for (const it of items) {
    if (it.kind === 'file') {
      const f = it.getAsFile()
      if (f) files.push(f)
    }
  }
  if (files.length) {
    ev.preventDefault()
    void handleAttachmentFiles(files)
  }
}

function removeStagedAtt(attId: string) {
  stagedAttachments.value = stagedAttachments.value.filter((a) => a.id !== attId)
}

function openLightbox(url: string, caption: string, meta?: RagRetrievedImage) {
  lightboxUrl.value = url
  lightboxCaption.value = caption
  lightboxImgMeta.value = meta || null
}

function onFeedClick(ev: MouseEvent) {
  const target = ev.target as HTMLElement | null
  if (target && target.tagName === 'IMG' && target.classList.contains('md-img')) {
    const imgEl = target as HTMLImageElement
    openLightbox(imgEl.src, imgEl.alt || '文献插图')
  }
}

function jumpFromLightbox() {
  if (!lightboxImgMeta.value) return
  const m = lightboxImgMeta.value
  lightboxUrl.value = ''
  jumpToSource(m.document_id, m.page_index, m.block_id)
}

const activeProfileId = computed(() => store.systemStatus?.active_ai_profile_id || 'local')
const expanded = computed(() => panelW.value >= 1020)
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
    return `${msgs.length}:${last ? last.content.length : 0}:${store.ragOpen}:${store.activeRagSessionId}`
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
    panelW.value = Math.min(880, window.innerWidth - 48)
    panelH.value = Math.min(720, window.innerHeight - 72)
  } else {
    panelW.value = Math.min(1180, window.innerWidth - 32)
    panelH.value = Math.min(880, window.innerHeight - 48)
  }
  clampPanelPos()
}

// Mobile horizontal swipe gestures to slide history drawer in/out without colliding with graphs/maps/tables
let touchSwipeStartX = 0
let touchSwipeStartY = 0
let touchSwipeBlocked = false

function onPanelTouchStart(ev: TouchEvent) {
  if (window.innerWidth > 768 || ev.touches.length !== 1) return
  const target = ev.target as HTMLElement | null
  touchSwipeBlocked = Boolean(
    target?.closest(
      '.geo-card, .kg-card, .md-table-wrap, .md-pre, .ctrl-row, .scope-row, input, select, textarea'
    )
  )
  touchSwipeStartX = ev.touches[0].clientX
  touchSwipeStartY = ev.touches[0].clientY
}

function onPanelTouchEnd(ev: TouchEvent) {
  if (touchSwipeBlocked || window.innerWidth > 768 || !ev.changedTouches.length) return
  const dx = ev.changedTouches[0].clientX - touchSwipeStartX
  const dy = ev.changedTouches[0].clientY - touchSwipeStartY
  if (Math.abs(dy) > 55) return
  if (!sidebarShown.value && touchSwipeStartX <= 56 && dx > 60) {
    sidebarShown.value = true
  } else if (sidebarShown.value && dx < -50) {
    sidebarShown.value = false
  }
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
  const MIN_W = 380
  const MIN_H = 420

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
  if (!store.isAdmin) return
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
  await store.sendGlobalRag(q, [])
}

async function submitRag() {
  const q = inputText.value.trim()
  const atts = [...stagedAttachments.value]
  if (!q && !atts.length) return
  inputText.value = ''
  stagedAttachments.value = []
  pickerOpen.value = false
  await store.sendGlobalRag(q, atts)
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
  box-shadow: 0 20px 54px rgba(17, 24, 39, 0.24);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.resize-handle { position: absolute; z-index: 8; }
.resize-n { top: 0; left: 12px; right: 12px; height: 7px; cursor: ns-resize; }
.resize-s { bottom: 0; left: 12px; right: 12px; height: 7px; cursor: ns-resize; }
.resize-e { top: 12px; bottom: 12px; right: 0; width: 7px; cursor: ew-resize; }
.resize-w { top: 12px; bottom: 12px; left: 0; width: 7px; cursor: ew-resize; }
.resize-nw { top: 0; left: 0; width: 14px; height: 14px; cursor: nwse-resize; z-index: 9; }
.resize-ne { top: 0; right: 0; width: 14px; height: 14px; cursor: nesw-resize; z-index: 9; }
.resize-sw { bottom: 0; left: 0; width: 14px; height: 14px; cursor: nesw-resize; z-index: 9; }
.resize-se {
  right: 0; bottom: 0; width: 18px; height: 18px; cursor: nwse-resize; z-index: 9;
  background: linear-gradient(315deg, rgba(49, 81, 216, 0.35) 0 42%, transparent 45%);
  border-bottom-right-radius: 16px;
}

.rag-head {
  padding: 10px 14px;
  background: #f8faff;
  border-bottom: 1px solid var(--c-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: grab;
  user-select: none;
}
.rag-head.dragging { cursor: grabbing; }
.head-left { display: flex; align-items: center; gap: 8px; min-width: 0; }
.head-left h3 { font-size: 14.5px; margin: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.head-ico { color: var(--c-accent); flex-shrink: 0; }
.head-actions { display: flex; align-items: center; gap: 5px; flex-shrink: 0; }

.export-wrap { position: relative; }
.export-menu {
  position: absolute;
  top: 100%;
  right: 0;
  margin-top: 4px;
  z-index: 30;
  min-width: 175px;
  padding: 5px;
  border-radius: 10px;
  background: var(--c-panel);
  border: 1px solid var(--c-border-strong);
  box-shadow: 0 12px 28px rgba(15, 23, 42, 0.18);
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.export-menu button {
  text-align: left;
  padding: 7px 10px;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: var(--c-text);
  font-size: 12.5px;
  cursor: pointer;
}
.export-menu button:hover {
  background: var(--c-accent-soft);
  color: var(--c-accent);
}

.rag-body {
  flex: 1;
  min-height: 0;
  display: flex;
  position: relative;
}
.rag-body.drop-active::after {
  content: '松开即可上传图片或文档附件';
  position: absolute;
  inset: 10px;
  z-index: 40;
  border: 2px dashed var(--c-accent);
  border-radius: 14px;
  background: rgba(239, 246, 255, 0.9);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 15px;
  font-weight: 700;
  color: var(--c-accent);
}

/* ChatGPT-Style Sidebar */
.rag-sidebar {
  width: 224px;
  flex-shrink: 0;
  border-right: 1px solid var(--c-border);
  background: var(--c-panel-subtle, #f8fafc);
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.sb-top { padding: 10px; border-bottom: 1px solid var(--c-border); }
.sb-new-btn { width: 100%; justify-content: center; gap: 6px; height: 34px; font-size: 12.5px; }
.sb-list { flex: 1; min-height: 0; overflow-y: auto; padding: 8px; display: flex; flex-direction: column; gap: 4px; }
.sb-empty { padding: 18px 8px; font-size: 12px; color: var(--c-text-muted); text-align: center; }
.sb-item {
  padding: 8px 9px;
  border-radius: 9px;
  cursor: pointer;
  border: 1px solid transparent;
  transition: background 0.15s;
}
.sb-item:hover { background: var(--c-bg); }
.sb-item.active {
  background: var(--c-accent-soft);
  border-color: var(--c-accent-line);
}
.sb-item-row { display: flex; align-items: center; gap: 6px; }
.sb-ico { color: var(--c-text-muted); flex-shrink: 0; }
.sb-title {
  flex: 1; min-width: 0; font-size: 12.5px; font-weight: 500;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: var(--c-text);
}
.sb-item-acts { display: flex; gap: 2px; opacity: 0.7; }
.sb-item:hover .sb-item-acts { opacity: 1; }
.sb-act-btn {
  border: none; background: transparent; padding: 2px 4px; border-radius: 5px;
  color: var(--c-text-muted); cursor: pointer;
}
.sb-act-btn:hover { background: rgba(148, 163, 184, 0.2); color: var(--c-text); }
.sb-act-btn.danger:hover { color: #dc2626; }
.sb-meta {
  display: flex; justify-content: space-between; margin-top: 3px;
  font-size: 10.5px; color: var(--c-text-muted);
}
.sb-rename-input { width: 100%; height: 28px; font-size: 12px; padding: 2px 8px; }

.rag-main {
  flex: 1;
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.rag-controls {
  padding: 9px 14px;
  border-bottom: 1px solid var(--c-border);
  background: var(--c-panel);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.ctrl-row,
.scope-row { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
.ctrl-select {
  flex: 1; min-width: 140px; height: 34px; line-height: 32px;
  padding: 0 26px 0 10px; font-size: 12.5px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.ctrl-btn { height: 34px; padding: 0 11px; font-size: 12px; box-shadow: none; }
.mem-pill { border: 1px solid var(--c-border); color: var(--c-text-muted); }
.mem-pill.mem-on {
  background: rgba(16, 185, 129, 0.1);
  border-color: rgba(16, 185, 129, 0.35);
  color: #047857;
  font-weight: 600;
}

.doc-picker {
  padding: 10px; border-radius: 10px; background: var(--c-bg); border: 1px solid var(--c-border);
  display: flex; flex-direction: column; gap: 8px;
}
.picker-bar { display: flex; gap: 8px; }
.picker-done { margin-left: auto; }
.picker-mini { height: 30px; padding: 0 10px; font-size: 12px; }
.picker-list { max-height: 130px; overflow-y: auto; display: flex; flex-direction: column; gap: 6px; }
.picker-item { display: flex; align-items: center; gap: 8px; cursor: pointer; }
.picker-name { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

/* Messages Area */
.rag-msgs {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.rag-empty {
  padding: 30px 12px;
  text-align: center;
  display: flex;
  flex-direction: column;
  gap: 10px;
  align-items: center;
}
.empty-avatar {
  width: 50px; height: 50px; border-radius: 16px;
  background: linear-gradient(135deg, #2563eb, #6366f1);
  color: #fff; display: grid; place-items: center;
  box-shadow: 0 10px 24px rgba(37, 99, 235, 0.28);
}
.empty-sub { font-size: 12.5px; color: var(--c-text-muted); max-width: 480px; margin: 0; }
.starter-list { display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; }

.rag-msg { display: flex; flex-direction: column; }
.user-bubble-wrap { display: flex; flex-direction: column; align-items: flex-end; gap: 4px; }
.msg-meta-row {
  display: flex; align-items: center; gap: 7px; flex-wrap: wrap;
  font-size: 11.5px; color: var(--c-text-muted);
}
.user-meta { justify-content: flex-end; }
.role-lbl { font-weight: 600; color: var(--c-text); font-size: 12px; }
.user-meta .role-lbl { color: var(--c-accent); }
.meta-chip {
  font-size: 10.5px; padding: 1px 7px; border-radius: 999px;
  background: var(--c-bg); border: 1px solid var(--c-border);
}
.meta-chip.mem { color: #047857; border-color: rgba(16, 185, 129, 0.3); background: rgba(16, 185, 129, 0.08); }
.msg-act-btn {
  margin-left: auto; display: inline-flex; align-items: center; gap: 4px;
  padding: 2px 8px; font-size: 11px; border-radius: 6px;
  border: 1px solid var(--c-border); background: var(--c-panel); color: var(--c-text-muted); cursor: pointer;
}
.msg-act-btn:hover { color: var(--c-accent); border-color: var(--c-accent-line); }

.asst-row { display: flex; align-items: flex-start; gap: 10px; width: 100%; }
.asst-avatar {
  width: 28px; height: 28px; border-radius: 9px; flex-shrink: 0; margin-top: 2px;
  background: linear-gradient(135deg, #2563eb, #4f46e5);
  color: #fff; display: grid; place-items: center;
}
.asst-col { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 8px; }

.rag-bubble {
  padding: 12px 15px;
  border-radius: 14px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  word-break: break-word;
}
.user-bubble {
  max-width: 84%;
  background: linear-gradient(135deg, #2541b8, #3b5bfd);
  border-color: transparent;
  color: #fff;
  border-bottom-right-radius: 4px;
}
.user-txt { white-space: pre-wrap; font-size: 13.5px; line-height: 1.55; }
.asst-bubble { width: 100%; border-top-left-radius: 4px; }

.msg-att-grid { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }
.msg-att-img {
  max-width: 180px; max-height: 140px; border-radius: 8px; object-fit: cover;
  border: 1px solid rgba(255, 255, 255, 0.35); cursor: zoom-in;
}
.msg-att-doc {
  display: inline-flex; align-items: center; gap: 5px; font-size: 11.5px;
  padding: 3px 9px; border-radius: 7px; background: rgba(255, 255, 255, 0.18);
}

.wait-txt { color: var(--c-text-muted); font-size: 13px; }
.stream-cursor {
  display: inline-block; width: 2px; height: 1.05em; margin-left: 3px;
  vertical-align: text-bottom; background: var(--c-accent);
  animation: blinkRag 0.9s steps(2, start) infinite;
}
@keyframes blinkRag { 0%, 49% { opacity: 1; } 50%, 100% { opacity: 0; } }

.agent-head-badge {
  font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px;
  background: var(--c-accent-soft); color: var(--c-accent); border: 1px solid var(--c-accent-line);
}
.agent-intro-chips { display: flex; flex-wrap: wrap; justify-content: center; gap: 6px; margin-bottom: 8px; }
.agent-pill {
  font-size: 11.5px; padding: 3px 9px; border-radius: 999px;
  background: var(--c-panel); border: 1px solid var(--c-border); color: var(--c-text-muted);
}

.agent-thought-card {
  width: 100%;
  border-radius: 10px;
  border: 1px solid var(--c-border);
  background: var(--c-panel-subtle, #f8fafc);
  overflow: hidden;
}
.agent-thought-card.running { border-color: var(--c-accent-line); box-shadow: 0 0 0 2px var(--c-accent-soft); }
.agent-thought-head {
  width: 100%; display: flex; align-items: center; justify-content: space-between;
  gap: 8px; padding: 8px 12px; background: transparent; border: none;
  cursor: pointer; color: var(--c-text); font-size: 12px; text-align: left;
}
.agent-thought-title { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; min-width: 0; }
.agent-dot { width: 8px; height: 8px; border-radius: 50%; background: #10b981; flex-shrink: 0; }
.agent-dot.pulse { background: var(--c-accent); animation: pulseAgent 1.1s ease-in-out infinite; }
@keyframes pulseAgent { 0%, 100% { transform: scale(1); opacity: 1; } 50% { transform: scale(1.4); opacity: 0.55; } }
.agent-intent-tag {
  font-size: 11px; padding: 1px 7px; border-radius: 999px;
  background: var(--c-panel); border: 1px solid var(--c-border); color: var(--c-text-muted);
}
.agent-toggle-lbl { font-size: 11.5px; color: var(--c-accent); white-space: nowrap; }
.agent-steps-list {
  padding: 8px 12px 10px; border-top: 1px dashed var(--c-border);
  display: flex; flex-direction: column; gap: 8px;
}
.agent-step-row {
  background: var(--c-panel); border: 1px solid var(--c-border);
  border-radius: 8px; padding: 7px 10px; display: flex; flex-direction: column; gap: 5px;
}
.agent-step-top { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
.step-state-badge { font-size: 10.5px; font-weight: 600; padding: 1px 6px; border-radius: 4px; }
.step-state-badge.done { background: rgba(16, 185, 129, 0.14); color: #047857; }
.step-state-badge.running { background: var(--c-accent-soft); color: var(--c-accent); }
.step-title { font-size: 12px; color: var(--c-text); }
.step-dur { margin-left: auto; font-size: 11px; color: var(--c-text-muted); }
.step-thought { font-size: 12px; line-height: 1.5; color: var(--c-text-muted); white-space: pre-wrap; }
.step-subqs, .step-badges { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; }
.subq-lbl { font-size: 11px; color: var(--c-text-muted); }
.subq-chip {
  font-size: 11px; padding: 2px 7px; border-radius: 6px;
  background: var(--c-accent-soft); color: var(--c-accent); border: 1px solid var(--c-accent-line);
}
.step-mini-badge {
  font-size: 10.5px; padding: 1px 7px; border-radius: 999px;
  background: var(--c-bg); border: 1px solid var(--c-border); color: var(--c-text-muted);
}

/* Rendered Markdown */
.rag-md { font-size: 13.5px; line-height: 1.68; color: var(--c-text); }
.rag-md :deep(.md-h) { margin: 14px 0 8px; font-weight: 700; color: var(--c-text); line-height: 1.35; }
.rag-md :deep(.md-h1) { font-size: 17px; padding-bottom: 6px; border-bottom: 1px solid var(--c-border); margin-top: 2px; }
.rag-md :deep(.md-h2) { font-size: 15.5px; padding-left: 8px; border-left: 3px solid var(--c-accent); }
.rag-md :deep(.md-h3) { font-size: 14px; color: var(--c-accent); }
.rag-md :deep(.md-h4) { font-size: 13.5px; }
.rag-md :deep(.md-p) { margin: 6px 0; }
.rag-md :deep(strong) { font-weight: 700; color: var(--c-text); }
.rag-md :deep(.md-hr) { border: none; border-top: 1px solid var(--c-border); margin: 12px 0; }
.rag-md :deep(.md-quote) {
  margin: 8px 0; padding: 7px 12px; border-left: 3px solid var(--c-accent);
  background: var(--c-panel); border-radius: 0 8px 8px 0; color: var(--c-text-muted); font-size: 12.8px; line-height: 1.6;
}
.rag-md :deep(.md-list) { margin: 6px 0 8px; padding-left: 20px; }
.rag-md :deep(.md-list li) { margin: 4px 0; }
.rag-md :deep(.md-li-sub) { margin-left: 14px; }
.rag-md :deep(.md-sub-line) { margin-top: 3px; padding-left: 8px; color: var(--c-text-muted); font-size: 12.8px; }
.rag-md :deep(.md-table-wrap) {
  width: 100%; overflow-x: auto; margin: 10px 0;
  border: 1px solid var(--c-border); border-radius: 8px; background: var(--c-panel);
}
.rag-md :deep(.md-table) { width: 100%; border-collapse: collapse; font-size: 12.5px; line-height: 1.5; }
.rag-md :deep(.md-table th), .rag-md :deep(.md-table td) {
  padding: 7px 10px; border-bottom: 1px solid var(--c-border); border-right: 1px solid var(--c-border); vertical-align: top;
}
.rag-md :deep(.md-table th:last-child), .rag-md :deep(.md-table td:last-child) { border-right: none; }
.rag-md :deep(.md-table tbody tr:last-child td) { border-bottom: none; }
.rag-md :deep(.md-table thead th) { background: var(--c-panel-subtle, #f1f5f9); font-weight: 600; white-space: nowrap; }
.rag-md :deep(.md-table tbody tr:nth-child(even)) { background: rgba(148, 163, 184, 0.05); }
.rag-md :deep(.md-inline-code) {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px;
  padding: 1px 5px; border-radius: 4px; background: rgba(148, 163, 184, 0.16);
}
.rag-md :deep(.md-pre) {
  margin: 8px 0; padding: 10px 12px; border-radius: 8px; background: #0f172a; color: #e2e8f0; overflow-x: auto; font-size: 12px;
}
.rag-md :deep(.md-cite-chip) {
  display: inline-block; font-size: 11.5px; padding: 1px 6px; margin: 0 2px; border-radius: 5px;
  background: var(--c-accent-soft); color: var(--c-accent); border: 1px solid var(--c-accent-line); font-weight: 500;
}
.rag-md :deep(.md-figure) {
  margin: 10px 0; padding: 8px; border-radius: 10px;
  border: 1px solid var(--c-border); background: var(--c-panel); text-align: center;
}
.rag-md :deep(.md-img) {
  max-width: 100%; max-height: 280px; border-radius: 6px; cursor: zoom-in; object-fit: contain;
}
.rag-md :deep(.md-figcaption) { margin-top: 5px; font-size: 11.5px; color: var(--c-text-muted); }

/* Image Retrieval Gallery */
.rag-img-gallery {
  width: 100%; padding: 10px 12px; border-radius: 10px;
  border: 1px solid var(--c-border); background: var(--c-panel);
  display: flex; flex-direction: column; gap: 8px;
}
.gallery-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12px; }
.gallery-tip { font-size: 11px; color: var(--c-text-muted); }
.gallery-grid {
  display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px;
}
.gallery-card {
  margin: 0; border-radius: 8px; border: 1px solid var(--c-border); background: var(--c-bg);
  overflow: hidden; display: flex; flex-direction: column;
}
.gallery-thumb-wrap { position: relative; height: 110px; background: #e2e8f0; cursor: zoom-in; }
.gallery-thumb { width: 100%; height: 100%; object-fit: cover; display: block; }
.gallery-kind-tag {
  position: absolute; top: 6px; left: 6px; font-size: 10px; font-weight: 600;
  padding: 1px 6px; border-radius: 999px; background: rgba(15, 23, 42, 0.72); color: #fff;
}
.gallery-cap { padding: 7px 8px; display: flex; flex-direction: column; gap: 4px; flex: 1; }
.gallery-doc { font-size: 11px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.gallery-txt {
  font-size: 11px; color: var(--c-text-muted); line-height: 1.4;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}

/* Evidence Box & Citations */
.evidence-box {
  width: 100%; margin-top: 4px; padding-top: 8px; border-top: 1px dashed var(--c-border);
  display: flex; flex-direction: column; gap: 8px;
}
.evidence-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; cursor: pointer; }
.ev-summary { font-size: 11.5px; color: var(--c-text-muted); }
.ev-toggle-btn {
  padding: 3px 9px; font-size: 11.5px; border-radius: 6px; border: 1px solid var(--c-border);
  background: var(--c-panel); color: var(--c-accent); cursor: pointer; font-weight: 500;
}
.evidence-detail { display: flex; flex-direction: column; gap: 8px; }
.ev-terms-block {
  background: var(--c-panel); border: 1px solid var(--c-border); border-radius: 8px;
  padding: 8px 10px; display: flex; flex-direction: column; gap: 6px;
}
.ev-sub-title { font-size: 11.5px; font-weight: 600; color: var(--c-text-muted); }
.ev-terms-rows { display: flex; flex-wrap: wrap; gap: 5px; }
.ev-lang-chip {
  font-size: 11px; padding: 2px 8px; border-radius: 999px;
  background: var(--c-bg); border: 1px solid var(--c-border); color: var(--c-text);
}
.ev-snippets { display: flex; flex-direction: column; gap: 8px; max-height: 300px; overflow-y: auto; }
.ev-snippet-card {
  background: var(--c-panel); border: 1px solid var(--c-border); border-radius: 8px;
  padding: 8px 10px; display: flex; flex-direction: column; gap: 5px;
}
.ev-snip-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
.ev-snip-meta { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; min-width: 0; flex: 1; }
.sim-badge { font-size: 11px; font-weight: 600; padding: 1px 7px; border-radius: 999px; white-space: nowrap; }
.sim-high { background: rgba(16, 185, 129, 0.14); color: #047857; border: 1px solid rgba(16, 185, 129, 0.35); }
.sim-mid { background: rgba(59, 130, 246, 0.12); color: #1d4ed8; border: 1px solid rgba(59, 130, 246, 0.3); }
.sim-low { background: rgba(107, 114, 128, 0.12); color: #4b5563; border: 1px solid rgba(107, 114, 128, 0.25); }
.lang-mini-badge {
  font-size: 10.5px; padding: 1px 6px; border-radius: 4px;
  background: var(--c-bg); border: 1px solid var(--c-border); color: var(--c-text-muted); white-space: nowrap;
}
.ev-doc-name { font-size: 12px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 280px; }
.ev-jump-btn {
  font-size: 11px; padding: 2px 8px; border-radius: 6px;
  border: 1px solid var(--c-accent-line); background: var(--c-accent-soft); color: var(--c-accent); cursor: pointer;
}
.ev-jump-btn:hover { background: var(--c-accent); color: #fff; }
.ev-matched-line { font-size: 11px; color: var(--c-text-muted); }
.ev-snip-zh { font-size: 12px; line-height: 1.5; }
.ev-snip-orig { font-size: 11.5px; line-height: 1.45; color: var(--c-text-muted); padding-top: 3px; border-top: 1px dotted var(--c-border); }

.cite-list { display: flex; flex-wrap: wrap; gap: 6px; }
.cite-pill {
  padding: 3px 10px; border-radius: 999px; border: 1px solid var(--c-accent-line);
  background: var(--c-accent-soft); color: var(--c-accent); font-size: 11.5px; cursor: pointer;
}
.cite-pill:hover { background: var(--c-accent); color: #fff; }

/* Settings Panel */
.param-summary-chip {
  font-size: 11px; color: var(--c-text-muted); background: var(--c-bg);
  border: 1px solid var(--c-border); border-radius: 999px; padding: 3px 9px; white-space: nowrap;
}
.rag-settings-panel {
  padding: 11px 14px; border-radius: 10px; border: 1px solid var(--c-border);
  background: var(--c-panel-subtle, #f8fafc); display: flex; flex-direction: column; gap: 10px;
  max-height: 280px; overflow-y: auto;
}
.rs-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px 14px; }
.rs-field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; }
.rs-field span { color: var(--c-text-muted); font-weight: 500; }
.rs-select { width: 100%; padding: 5px 8px; font-size: 12px; border-radius: 7px; border: 1px solid var(--c-border); background: var(--c-panel); }
.rs-range { width: 100%; accent-color: var(--c-accent); }
.rs-checks { display: flex; flex-wrap: wrap; gap: 8px 16px; }
.rs-chk { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; cursor: pointer; }
.rs-foot {
  display: flex; align-items: center; justify-content: flex-end; gap: 10px; flex-wrap: wrap;
  padding-top: 6px; border-top: 1px dashed var(--c-border);
}
.rs-tip { margin-right: auto; font-size: 11.5px; color: #047857; }

/* Composer */
.composer-wrap {
  border-top: 1px solid var(--c-border);
  background: var(--c-panel);
  padding: 8px 12px 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.staged-atts { display: flex; flex-wrap: wrap; gap: 8px; }
.staged-chip {
  display: inline-flex; align-items: center; gap: 7px;
  padding: 5px 8px; border-radius: 10px; border: 1px solid var(--c-border);
  background: var(--c-bg); max-width: 240px;
}
.staged-thumb { width: 34px; height: 34px; border-radius: 6px; object-fit: cover; cursor: zoom-in; }
.staged-info { display: flex; flex-direction: column; min-width: 0; }
.staged-name { font-size: 11.5px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 140px; }
.staged-sub { font-size: 10.5px; color: var(--c-text-muted); }
.staged-rm { border: none; background: transparent; cursor: pointer; font-size: 15px; color: var(--c-text-muted); }
.staged-chip.loading { font-size: 12px; color: var(--c-accent); }

.rag-input-bar { display: flex; align-items: flex-end; gap: 8px; }
.att-btn { height: 38px; width: 38px; padding: 0; justify-content: center; flex-shrink: 0; }
.rag-textarea {
  flex: 1; min-width: 0; min-height: 38px; max-height: 110px; resize: vertical;
  padding: 8px 11px; line-height: 1.45; font-family: inherit;
}
.send-btn { height: 38px; flex-shrink: 0; }

/* Lightbox */
.lightbox-mask {
  position: fixed; inset: 0; z-index: 150; background: rgba(15, 23, 42, 0.72);
  display: grid; place-items: center; padding: 20px;
}
.lightbox-card {
  max-width: 92vw; max-height: 90vh; background: var(--c-panel); border-radius: 14px;
  overflow: hidden; display: flex; flex-direction: column; box-shadow: 0 24px 60px rgba(0, 0, 0, 0.35);
}
.lightbox-top {
  padding: 10px 14px; border-bottom: 1px solid var(--c-border);
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
}
.lightbox-cap { font-size: 13px; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.lightbox-acts { display: flex; align-items: center; gap: 8px; flex-shrink: 0; }
.lightbox-img { max-width: 88vw; max-height: 78vh; object-fit: contain; background: #0f172a; }

.rag-sb-scrim {
  display: none;
}

@media (max-width: 768px) {
  .rag-fab { display: none; }
  .hide-sm { display: none; }
  .rag-float {
    left: 0 !important;
    top: var(--header-h) !important;
    width: 100% !important;
    height: calc(100dvh - var(--header-h)) !important;
    border-radius: 0;
    border-left: none;
    border-right: none;
    border-bottom: none;
    overscroll-behavior: contain;
  }
  .resize-handle, .agent-head-badge { display: none; }
  .rag-head {
    cursor: default;
    padding: 7px 10px;
    gap: 6px;
  }
  .head-left h3 {
    font-size: 14px;
  }
  .rag-sb-scrim {
    display: block;
    position: absolute;
    inset: 0;
    z-index: 24;
    background: rgba(15, 23, 42, 0.36);
    backdrop-filter: blur(2px);
  }
  .rag-sidebar {
    position: absolute;
    left: 0; top: 0; bottom: 0;
    z-index: 25;
    width: min(268px, 80vw);
    box-shadow: 12px 0 28px rgba(15, 23, 42, 0.25);
    overscroll-behavior: contain;
  }
  .rag-main {
    position: relative;
    min-width: 0;
    max-width: 100%;
    overflow-x: hidden;
  }
  .rag-controls {
    padding: 6px 10px;
    gap: 6px;
  }
  .ctrl-row,
  .scope-row {
    flex-wrap: nowrap;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    scrollbar-width: none;
    padding-bottom: 1px;
  }
  .ctrl-row::-webkit-scrollbar,
  .scope-row::-webkit-scrollbar {
    display: none;
  }
  .ctrl-select {
    flex: 0 0 auto;
    min-width: 112px;
    max-width: 158px;
    height: 30px;
    line-height: 28px;
    font-size: 12px;
  }
  .ctrl-btn,
  .param-summary-chip,
  .scope-row .seg {
    flex-shrink: 0;
    height: 30px;
  }
  .scope-row .seg button {
    height: 26px;
    padding: 0 10px;
    font-size: 12px;
  }
  /* Float settings/doc-picker cleanly over chat instead of crushing message list */
  .rag-settings-panel,
  .doc-picker {
    position: absolute;
    top: 6px;
    left: 8px;
    right: 8px;
    z-index: 30;
    max-height: min(420px, calc(100% - 18px));
    overflow-y: auto;
    box-shadow: 0 18px 42px rgba(15, 23, 42, 0.25);
    padding: 11px;
  }
  .rs-grid { grid-template-columns: 1fr; gap: 8px; }
  .ev-doc-name { max-width: 165px; }
  .rag-msgs {
    padding: 10px 10px 14px;
    gap: 12px;
    overscroll-behavior: contain;
    touch-action: pan-y;
    overflow-x: hidden;
  }
  .asst-col,
  .asst-bubble,
  .rag-md,
  .ev-snippet-card {
    min-width: 0;
    max-width: 100%;
    overflow-x: hidden;
  }
  .rag-bubble {
    padding: 10px 12px;
  }
  .user-bubble { max-width: 90%; }
  .asst-avatar { display: none; }
  .gallery-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .composer-wrap {
    padding: 7px 10px calc(7px + env(safe-area-inset-bottom));
  }
  .rag-textarea {
    font-size: 16px;
    min-height: 40px;
  }
  .att-btn,
  .send-btn {
    height: 40px;
  }
}
</style>
