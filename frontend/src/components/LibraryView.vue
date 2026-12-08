<template>
  <main class="lib-view">
    <div class="lib-inner">
      <div class="lib-head">
        <h2>个人图书馆</h2>
        <div class="head-actions">
          <button
            v-if="store.selectedIds.length"
            class="btn btn-primary"
            @click="askSelectedInRag"
          >
            <Icon name="sparkles" :size="17" />
            基于所选提问（{{ store.selectedIds.length }}）
          </button>
          <button
            v-if="store.selectedIds.length"
            class="btn"
            @click="store.openExport(store.selectedIds)"
          >
            <Icon name="download" :size="17" />
            批量导出（{{ store.selectedIds.length }}）
          </button>
          <button
            v-if="store.selectedIds.length"
            class="btn btn-danger-outline"
            @click="batchDelete"
          >
            <Icon name="trash" :size="17" />
            删除所选
          </button>
          <button
            class="btn"
            :class="{ 'btn-primary': liaozhaiOpen }"
            @click="toggleLiaozhaiAtlas"
          >
            <Icon name="globe" :size="17" />
            {{ liaozhaiOpen ? '收起聊斋地图' : '《聊斋》全球传播地图' }}
          </button>
          <button
            v-if="store.documents.length"
            class="btn"
            :class="{ 'btn-primary': atlasOpen }"
            @click="toggleLibraryAtlas"
          >
            <Icon name="mapPin" :size="17" />
            {{ atlasOpen ? '收起全库地图' : '全库时空传播地图' }}
          </button>
          <button
            v-if="store.documents.length"
            class="btn"
            :class="{ 'btn-primary': kgOpen }"
            @click="toggleLibraryKg"
          >
            <Icon name="network" :size="17" />
            {{ kgOpen ? '收起全局图谱' : '全局知识图谱' }}
          </button>
          <button class="btn btn-primary" @click="store.goHome()">
            <Icon name="plus" :size="17" />
            上传新文档
          </button>
        </div>
      </div>

      <!-- Liaozhai Global Dissemination Story Map (Reused Leaflet/Tile/Agent Framework) -->
      <section v-if="liaozhaiOpen" class="atlas-panel">
        <LiaozhaiAtlasMap
          :dataset="store.liaozhaiDataset"
          :loading="store.liaozhaiLoading"
          :uploading="store.liaozhaiUploading"
          :upload-action="store.uploadLiaozhaiDataset"
          @reset="store.resetLiaozhaiDataset"
          @ask-agent="onAtlasAskAgent"
        />
      </section>

      <!-- Global Knowledge-Base Cultural & Translation Diffusion Atlas -->
      <section v-if="atlasOpen && store.documents.length" class="atlas-panel">
        <div class="atlas-head">
          <div class="atlas-title-block">
            <h3>全局知识库 · 时空文化与译介传播地图</h3>
          </div>
          <div class="atlas-acts">
            <button
              class="btn"
              :disabled="store.libraryAtlasLoading"
              @click="askAtlasInRag"
            >
              <Icon name="sparkles" :size="16" />
              智能体深度解读传播史
            </button>
            <button
              class="btn btn-primary"
              :disabled="store.libraryAtlasLoading"
              @click="store.loadLibraryGeoAtlas(true)"
            >
              {{ store.libraryAtlasLoading ? '全库扫描构建中...' : '刷新全库传播图谱' }}
            </button>
          </div>
        </div>

        <div v-if="store.libraryAtlasLoading && !store.libraryGeoAtlas?.points?.length" class="atlas-loading">
          正在跨语种扫描馆藏文献年代、人物与地名坐标，并生成传播路径...
        </div>
        <div v-else-if="!store.libraryGeoAtlas || !store.libraryGeoAtlas.points?.length" class="atlas-loading">
          <span>{{ store.libraryGeoAtlas?.summary || '点击“刷新全库传播图谱”扫描个人知识库并构建地图路径' }}</span>
          <button class="btn btn-primary" @click="store.loadLibraryGeoAtlas(true)">立即构建全库地图</button>
        </div>
        <GeoMapCard
          v-else
          :map-data="store.libraryGeoAtlas"
          :tall="true"
          @jump="onAtlasJump"
          @ask-agent="onAtlasAskAgent"
        />
      </section>

      <!-- Global Ontology-Driven Knowledge Graph & GraphRAG Hub -->
      <section v-if="kgOpen && store.documents.length" class="atlas-panel">
        <div class="atlas-head">
          <div class="atlas-title-block">
            <h3>全局本体知识图谱 · GraphRAG 中枢</h3>
          </div>
          <div class="atlas-acts">
            <button
              class="btn"
              :disabled="store.ontologyLoading || store.libraryKgLoading"
              @click="openOntologyEditor"
            >
              <Icon name="sliders" :size="16" />
              本体管理/手动扩充 (v{{ store.libraryOntology?.version || 1 }})
            </button>
            <button
              class="btn"
              :disabled="store.libraryKgLoading"
              @click="store.syncLibraryKg('incremental', true, 200)"
            >
              <Icon name="refresh" :size="16" />
              {{
                store.libraryKgLoading
                  ? `挖掘中 (${store.libraryKgProgress.processed}/${store.libraryKgProgress.total})`
                  : `增量更新新增文献${store.libraryKgGraph?.pending_docs ? ` (+${store.libraryKgGraph.pending_docs})` : ''}`
              }}
            </button>
            <button
              class="btn"
              :disabled="store.libraryKgLoading"
              @click="askKgInRag"
            >
              <Icon name="sparkles" :size="16" />
              智能体 GraphRAG 研判
            </button>
            <button
              class="btn btn-primary"
              :disabled="store.libraryKgLoading"
              @click="store.syncLibraryKg('rebuild', true, 200)"
            >
              基于本体全库重抽
            </button>
          </div>
        </div>

        <!-- Live Incremental / Rebuild Extraction Progress Bar -->
        <div v-if="store.libraryKgProgress.active" class="kg-progress-box">
          <div class="kg-prog-top">
            <strong>
              正在基于本体挖掘三元组并跨文献融合：
              {{ store.libraryKgProgress.processed }} / {{ store.libraryKgProgress.total }} 篇（{{ store.libraryKgProgress.pct }}%）
            </strong>
            <span v-if="store.libraryKgProgress.current_doc" class="kg-prog-doc">
              《{{ store.libraryKgProgress.current_doc }}》
            </span>
          </div>
          <div class="kg-prog-track">
            <div class="kg-prog-fill" :style="{ width: `${Math.max(4, store.libraryKgProgress.pct)}%` }" />
          </div>
        </div>

        <div v-if="store.libraryOntology" class="kg-ont-bar">
          <span class="ont-bar-lbl">当前本体（{{ store.libraryOntology.title }}）：</span>
          <span
            v-for="et in store.libraryOntology.entity_types"
            :key="et.name"
            class="ont-bar-tag"
            :title="et.description"
          >
            <i :style="{ background: et.color }" />{{ et.name }}
          </span>
        </div>

        <div v-if="store.libraryKgLoading && !store.libraryKgGraph?.nodes?.length" class="atlas-loading">
          正在基于领域本体抽提文献三元组并构建力导向知识图谱...
        </div>
        <div v-else-if="!store.libraryKgGraph || !store.libraryKgGraph.nodes?.length" class="atlas-loading">
          <span>暂无知识图谱节点</span>
          <button class="btn btn-primary" @click="store.syncLibraryKg('incremental', true, 200)">
            立即构建全局知识图谱
          </button>
        </div>
        <ForceKnowledgeGraph
          v-else
          :graph="store.libraryKgGraph"
          :ontology="store.libraryOntology"
          :tall="true"
          @jump="onAtlasJump"
          @ask-agent="onAtlasAskAgent"
        />
      </section>

      <OntologyEditorModal
        v-if="ontologyModalOpen && store.libraryOntology"
        :ontology="store.libraryOntology"
        :loading="store.ontologyLoading || store.libraryKgLoading"
        @close="ontologyModalOpen = false"
        @expand="store.loadLibraryOntology(true)"
        @save="onSaveOntology"
      />

      <!-- Search + Language / Country / Category / Time Filters -->
      <div class="filter-bar">
        <div class="search-wrap">
          <Icon name="search" :size="18" class="s-icon" />
          <input
            v-model="store.libQuery"
            class="input s-input"
            placeholder="全文检索文件名、OCR原文、中文译文或备注..."
            @keyup.enter="store.runLibrarySearch()"
          />
          <button class="btn btn-primary" :disabled="store.libSearching" @click="store.runLibrarySearch()">
            {{ store.libSearching ? '检索中...' : '全文检索' }}
          </button>
          <button
            v-if="store.libSearchHits.length || store.libQuery"
            class="btn"
            @click="clearSearch"
          >
            清空
          </button>
        </div>

        <div class="filters-row">
          <select v-model="store.libLanguage" class="select" aria-label="按语言筛选">
            <option value="">全部语言</option>
            <option v-for="l in store.availableLanguages" :key="l.code" :value="l.code">
              {{ l.name }}
            </option>
          </select>

          <select v-model="store.libCountry" class="select" aria-label="按国别筛选">
            <option value="">全部国别</option>
            <option v-for="c in store.availableCountries" :key="c" :value="c">
              {{ c }}
            </option>
          </select>

          <select v-model="store.libCategory" class="select" aria-label="按分类筛选">
            <option value="">全部分类</option>
            <option v-for="cat in store.availableCategories" :key="cat" :value="cat">
              {{ cat }}
            </option>
          </select>

          <select v-model="store.libDatePreset" class="select" aria-label="按时间段筛选">
            <option value="all">全部时间</option>
            <option value="today">今天</option>
            <option value="7d">近 7 天</option>
            <option value="30d">近 30 天</option>
            <option value="custom">自定义时间段</option>
          </select>

          <template v-if="store.libDatePreset === 'custom'">
            <input v-model="store.libDateFrom" type="date" class="input date-input" aria-label="开始日期" />
            <span>至</span>
            <input v-model="store.libDateTo" type="date" class="input date-input" aria-label="结束日期" />
          </template>
        </div>
      </div>

      <!-- Full-text Search Hits -->
      <section v-if="store.libSearchHits.length" class="hits-panel">
        <div class="hits-head">
          <h3>全文检索命中（{{ store.libSearchHits.length }} 条）</h3>
        </div>
        <div class="hits-list">
          <article
            v-for="(hit, idx) in store.libSearchHits"
            :key="hit.document_id + hit.block_id + idx"
            class="hit-card"
            @click="store.openDocument(hit.document_id, hit.page_index, hit.block_id)"
          >
            <div class="hit-top">
              <span class="hit-file">{{ hit.filename }}</span>
              <span class="hit-loc">第 {{ hit.page_index + 1 }} 页</span>
              <span v-if="hit.country" class="hit-loc">· {{ hit.country }}</span>
            </div>
            <div class="hit-snippet">{{ hit.snippet }}</div>
            <div v-if="hit.translated_snippet && hit.translated_snippet !== hit.snippet" class="hit-trans">
              译文：{{ hit.translated_snippet }}
            </div>
          </article>
        </div>
      </section>

      <!-- Visual Document Cards Grid -->
      <div class="lib-grid">
        <div v-if="!store.filteredLibraryDocs.length" class="empty-box">暂无符合条件的文档</div>

        <article
          v-for="doc in store.filteredLibraryDocs"
          :key="doc.id"
          class="doc-card"
          :class="{ selected: store.selectedIds.includes(doc.id) }"
          @click="store.openDocument(doc.id)"
        >
          <input
            type="checkbox"
            class="card-chk"
            :checked="store.selectedIds.includes(doc.id)"
            title="选择文档"
            @click.stop
            @change="store.toggleSelected(doc.id)"
          />

          <!-- Visual Cover Preview (Desktop grid only; hidden on mobile list layout) -->
          <div class="cover-box">
            <img
              v-if="doc.thumbnail_url && !brokenThumbs[doc.id]"
              :src="doc.thumbnail_url"
              :alt="doc.filename"
              loading="lazy"
              class="cover-img"
              :class="{ 'cover-figure': doc.has_figures }"
              @error="brokenThumbs[doc.id] = true"
            />
            <div v-else class="cover-fallback">
              <Icon name="docText" :size="34" />
              <span>{{ (doc.file_ext || 'DOC').replace('.', '').toUpperCase() }}</span>
            </div>
          </div>

          <div class="card-body">
            <div class="card-title" :title="doc.filename">{{ doc.filename }}</div>
            <div class="card-meta-line">
              <span>{{ STATUS_ZH[doc.status] || doc.status }}</span>
              <span v-if="doc.country"> · {{ doc.country }}</span>
              <span v-if="doc.languages.length"> · {{ doc.languages[0].name }}</span>
              <span> · {{ doc.page_count }} 页</span>
              <span v-if="doc.translation_status === 'completed'" class="meta-ok"> · 已译中文</span>
            </div>
            <div v-if="doc.notes" class="card-notes" :title="doc.notes">{{ doc.notes }}</div>
          </div>

          <div class="card-foot" @click.stop>
            <span class="cat-txt">{{ doc.category || '默认文档集' }}</span>
            <div class="foot-btns">
              <button
                v-if="doc.status === 'paused' || doc.status === 'failed' || (doc.status === 'completed' && (doc.translation_status === 'paused' || doc.translation_status === 'failed'))"
                type="button"
                class="btn btn-sm btn-primary"
                title="从已保存断点继续完成"
                @click="store.resumeDocument(doc.id)"
              >
                继续
              </button>
              <button
                v-else-if="doc.status === 'queued' || doc.status === 'processing'"
                type="button"
                class="btn btn-sm"
                title="暂停任务并保存已完成页进度"
                @click="store.pauseDocument(doc.id)"
              >
                暂停
              </button>
              <button class="btn btn-sm" @click="store.openDocument(doc.id)">阅读</button>
              <button class="btn btn-sm" title="编辑信息" @click="startEdit(doc)">编辑</button>
              <button
                v-if="doc.status === 'completed'"
                class="btn btn-sm"
                @click="store.openExport([doc.id])"
              >
                导出
              </button>
              <button class="btn btn-sm btn-danger-outline" title="删除" @click="confirmDelete(doc)">
                删除
              </button>
            </div>
          </div>
        </article>
      </div>
    </div>

    <!-- Edit Library Item Modal -->
    <div v-if="editingDoc" class="modal-mask" @click.self="editingDoc = null">
      <div class="edit-modal">
        <div class="edit-head">
          <h3>编辑图书馆条目</h3>
          <button class="icon-btn" @click="editingDoc = null">
            <Icon name="close" :size="20" />
          </button>
        </div>
        <div class="edit-body">
          <label class="f-row">
            <span>文档名称</span>
            <input v-model="editForm.filename" class="input" />
          </label>
          <label class="f-row">
            <span>分类合集</span>
            <input v-model="editForm.category" class="input" placeholder="例如：高棉文献 / 德语童话" />
          </label>
          <label class="f-row">
            <span>所属国别</span>
            <input v-model="editForm.country" class="input" placeholder="例如：柬埔寨 / 德国 / 中国" />
          </label>
          <label class="f-row">
            <span>备注说明</span>
            <textarea v-model="editForm.notes" class="edit-textarea" rows="3" placeholder="添加来源、年份或摘要备注..." />
          </label>
        </div>
        <div class="edit-foot">
          <button class="btn" @click="editingDoc = null">取消</button>
          <button class="btn btn-primary" :disabled="savingMeta" @click="saveEdit">
            {{ savingMeta ? '保存中...' : '保存修改' }}
          </button>
        </div>
      </div>
    </div>
  </main>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import Icon from './Icon.vue'
import GeoMapCard from './GeoMapCard.vue'
import LiaozhaiAtlasMap from './LiaozhaiAtlasMap.vue'
import ForceKnowledgeGraph from './ForceKnowledgeGraph.vue'
import OntologyEditorModal from './OntologyEditorModal.vue'
import { useOcrStore } from '@/stores/ocrStore'
import { STATUS_ZH, type DocumentSummary, type LibraryOntology } from '@/types/ocr'

const store = useOcrStore()
const liaozhaiOpen = ref(false)
const atlasOpen = ref(false)
const kgOpen = ref(false)
const ontologyModalOpen = ref(false)
const brokenThumbs = reactive<Record<string, boolean>>({})
const editingDoc = ref<DocumentSummary | null>(null)
const savingMeta = ref(false)
const editForm = reactive({
  filename: '',
  category: '',
  country: '',
  notes: '',
})

function clearSearch() {
  store.libQuery = ''
  store.libSearchHits = []
}

function askSelectedInRag() {
  store.openGlobalRag('selected', [...store.selectedIds])
}

function startEdit(doc: DocumentSummary) {
  editingDoc.value = doc
  editForm.filename = doc.filename
  editForm.category = doc.category || ''
  editForm.country = doc.country || ''
  editForm.notes = doc.notes || ''
}

async function saveEdit() {
  if (!editingDoc.value) return
  savingMeta.value = true
  try {
    await store.updateDocMeta(editingDoc.value.id, {
      filename: editForm.filename,
      category: editForm.category,
      country: editForm.country,
      notes: editForm.notes,
    })
    editingDoc.value = null
  } finally {
    savingMeta.value = false
  }
}

async function confirmDelete(doc: DocumentSummary) {
  if (!window.confirm(`确认从个人图书馆删除《${doc.filename}》？`)) return
  await store.removeDocument(doc.id)
}

async function batchDelete() {
  const ids = [...store.selectedIds]
  if (!ids.length || !window.confirm(`确认删除选中的 ${ids.length} 份文档？`)) return
  for (const id of ids) {
    await store.removeDocument(id)
  }
}

function toggleLiaozhaiAtlas() {
  liaozhaiOpen.value = !liaozhaiOpen.value
  if (liaozhaiOpen.value && !store.liaozhaiDataset && !store.liaozhaiLoading) {
    void store.loadLiaozhaiDataset(false)
  }
}

function toggleLibraryAtlas() {
  atlasOpen.value = !atlasOpen.value
  if (atlasOpen.value && !store.libraryGeoAtlas && !store.libraryAtlasLoading) {
    void store.loadLibraryGeoAtlas(false)
  }
}

function onAtlasJump(payload: { document_id: string; page_index: number; block_id: string }) {
  void store.openDocument(payload.document_id, payload.page_index, payload.block_id)
}

function askAtlasInRag() {
  store.openGlobalRag('all', [])
  void store.sendGlobalRag('请结合馆藏全部文献，梳理其中的核心人物、故事流转、母题演绎与多语种出版传译历程，并用地图标注路径与时间节点。')
}

function toggleLibraryKg() {
  kgOpen.value = !kgOpen.value
  if (kgOpen.value && !store.libraryKgGraph && !store.libraryKgLoading) {
    void store.loadLibraryKg()
  }
}

async function openOntologyEditor() {
  if (!store.libraryOntology) {
    await store.loadLibraryOntology(false)
  }
  ontologyModalOpen.value = true
}

async function onSaveOntology(payload: LibraryOntology, rebuildAfter: boolean) {
  await store.saveLibraryOntology(payload)
  ontologyModalOpen.value = false
  if (rebuildAfter) {
    await store.syncLibraryKg('rebuild', false, 24)
  }
}

function askKgInRag() {
  store.openGlobalRag('all', [])
  void store.sendGlobalRag('请启用 GraphRAG 基于全局本体知识图谱与全部馆藏文献，深度梳理核心实体、人物关系、故事母题演变及跨语种译介关联网络。')
}

function onAtlasAskAgent(prompt: string) {
  store.openGlobalRag('all', [])
  void store.sendGlobalRag(prompt)
}
</script>

<style scoped>
.lib-view {
  flex: 1;
  min-width: 0;
  min-height: 0;
  overflow-y: auto;
  background: var(--c-bg);
  padding: 18px 20px;
}

.lib-inner {
  width: 100%;
  max-width: none;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.lib-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.head-actions {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.atlas-panel {
  border-radius: 14px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  box-shadow: var(--shadow-sm);
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.atlas-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.atlas-title-block h3 {
  margin: 0;
  font-size: 16px;
  color: var(--c-text);
}
.atlas-sub {
  margin: 3px 0 0;
  font-size: 12.5px;
  color: var(--c-text-3);
}
.atlas-acts {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.atlas-loading {
  padding: 34px 16px;
  text-align: center;
  color: var(--c-text-3);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}

.btn-danger-outline {
  color: var(--c-danger);
  border-color: rgba(201, 42, 42, 0.35);
}
.btn-danger-outline:hover:not(:disabled) {
  background: rgba(201, 42, 42, 0.08);
  border-color: var(--c-danger);
}

/* Visual overview bar */
.viz-strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}
.viz-card {
  padding: 14px 18px;
  border-radius: 12px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  box-shadow: var(--shadow-sm);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.viz-wide {
  grid-column: span 2;
}
.viz-label {
  color: var(--c-text-3);
}
.viz-val {
  font-size: 16pt;
  font-weight: 700;
  color: var(--c-text);
}
.viz-bar {
  height: 7px;
  border-radius: 999px;
  background: var(--c-bg);
  overflow: hidden;
}
.viz-bar > i {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, var(--c-accent), #6b81f2);
}

.lang-bar {
  height: 10px;
  border-radius: 999px;
  overflow: hidden;
  display: flex;
  gap: 2px;
  background: var(--c-bg);
}
.lang-seg {
  display: block;
  height: 100%;
}
.lang-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  color: var(--c-text-2);
}
.legend-item {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.legend-item i {
  width: 9px;
  height: 9px;
  border-radius: 50%;
}

.filter-bar {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  border-radius: 12px;
  box-shadow: var(--shadow-sm);
}

.search-wrap {
  position: relative;
  display: flex;
  gap: 10px;
  align-items: center;
}
.s-icon {
  position: absolute;
  left: 14px;
  color: var(--c-text-3);
}
.s-input {
  flex: 1;
  min-width: 0;
  padding-left: 40px;
}

.filters-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}
.filters-row .select {
  min-width: 150px;
}

.hits-panel {
  background: var(--c-panel);
  border: 1px solid var(--c-accent-line);
  border-radius: 12px;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.hits-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 360px;
  overflow-y: auto;
}
.hit-card {
  padding: 12px 14px;
  border-radius: 10px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.hit-card:hover {
  border-color: var(--c-accent);
}
.hit-top {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.hit-file {
  font-weight: 700;
  color: var(--c-accent);
}
.hit-loc,
.hit-trans {
  color: var(--c-text-2);
}

.lib-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(300px, 100%), 1fr));
  gap: 16px;
}
.empty-box {
  grid-column: 1 / -1;
  padding: 48px;
  text-align: center;
  color: var(--c-text-3);
}

.doc-card {
  position: relative;
  border-radius: 14px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  box-shadow: var(--shadow-sm);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  transition: border-color 0.2s var(--ease), box-shadow 0.2s var(--ease), transform 0.2s var(--ease);
}
.doc-card:hover {
  border-color: var(--c-accent-line);
  box-shadow: var(--shadow-md);
  transform: translateY(-2px);
}
.doc-card.selected {
  border-color: var(--c-accent);
  box-shadow: 0 0 0 2px var(--c-accent-soft);
}

.cover-box {
  position: relative;
  height: 164px;
  background: var(--c-canvas);
  border-bottom: 1px solid var(--c-border);
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
}
.cover-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: top center;
  transition: transform 0.35s var(--ease);
}
.cover-img.cover-figure {
  object-fit: contain;
  background: #ffffff;
  padding: 8px;
}
.doc-card:hover .cover-img {
  transform: scale(1.03);
}
.cover-fallback {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  color: var(--c-text-3);
  font-weight: 700;
}

.card-chk {
  position: absolute;
  top: 10px;
  left: 10px;
  z-index: 3;
  width: 20px;
  height: 20px;
  accent-color: var(--c-accent);
  cursor: pointer;
}

.card-body {
  padding: 14px 16px 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  flex: 1;
}
.card-title {
  font-weight: 700;
  color: var(--c-text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.card-meta-line {
  color: var(--c-text-2);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.meta-ok {
  color: var(--c-accent);
  font-weight: 600;
}
.card-notes {
  color: var(--c-text-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 14px 12px;
  border-top: 1px solid var(--c-border);
  background: #fafbfd;
}
.cat-txt {
  color: var(--c-text-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.foot-btns {
  display: flex;
  gap: 6px;
  flex-shrink: 0;
}
.btn-sm {
  height: 32px;
  padding: 0 10px;
  box-shadow: none;
}

/* Edit modal */
.modal-mask {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  z-index: 110;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}
.edit-modal {
  width: 100%;
  max-width: 520px;
  background: var(--c-panel);
  border-radius: 14px;
  border: 1px solid var(--c-border);
  box-shadow: 0 18px 48px rgba(0, 0, 0, 0.2);
}
.kg-progress-box {
  padding: 10px 12px;
  border-radius: 10px;
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.kg-prog-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 12.5px;
  color: #1e3a8a;
}
.kg-prog-doc {
  font-size: 12px;
  color: #2563eb;
  max-width: 340px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.kg-prog-track {
  width: 100%;
  height: 8px;
  border-radius: 999px;
  background: #dbeafe;
  overflow: hidden;
}
.kg-prog-fill {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #2563eb, #6366f1);
  transition: width 0.25s ease;
}
.kg-ont-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  padding: 6px 10px;
  border-radius: 8px;
  background: #f8fafc;
  border: 1px dashed var(--c-border);
  margin-bottom: 10px;
}
.ont-bar-lbl {
  font-size: 12px;
  font-weight: 600;
  color: var(--c-text-2);
}
.ont-bar-tag {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11.5px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #ffffff;
  border: 1px solid var(--c-border);
  color: var(--c-text);
}
.ont-bar-tag i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  display: inline-block;
}
.edit-head {
  padding: 16px 20px;
  border-bottom: 1px solid var(--c-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.edit-body {
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.f-row {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.f-row span {
  font-weight: 600;
  color: var(--c-text-2);
}
.edit-textarea {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--c-border-strong);
  border-radius: var(--radius);
  resize: vertical;
}
.edit-foot {
  padding: 14px 20px;
  border-top: 1px solid var(--c-border);
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

@media (max-width: 960px) {
  .viz-strip {
    grid-template-columns: 1fr 1fr;
  }
  .viz-wide {
    grid-column: span 2;
  }
}
@media (max-width: 768px) {
  .lib-view {
    padding: 10px 10px 26px;
    overflow-x: hidden;
  }
  .lib-inner {
    gap: 10px;
  }
  .lib-head {
    gap: 8px;
  }
  .head-actions {
    width: 100%;
    gap: 6px;
  }
  .head-actions .btn {
    height: 34px;
    padding: 0 11px;
    font-size: 13px;
    flex: 1 1 auto;
  }
  .atlas-panel {
    padding: 10px;
    gap: 8px;
  }
  .atlas-head {
    gap: 8px;
  }
  .atlas-title-block h3 {
    font-size: 14.5px;
  }
  .atlas-acts {
    width: 100%;
    gap: 6px;
  }
  .atlas-acts .btn {
    height: 32px;
    padding: 0 10px;
    font-size: 12px;
    flex: 1 1 auto;
  }
  .kg-ont-bar {
    flex-wrap: nowrap;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    scrollbar-width: none;
    margin-bottom: 4px;
    padding: 6px 8px;
  }
  .kg-ont-bar::-webkit-scrollbar {
    display: none;
  }
  .ont-bar-lbl,
  .ont-bar-tag {
    flex-shrink: 0;
  }
  .filter-bar {
    padding: 10px;
    gap: 8px;
  }
  .search-wrap {
    flex-wrap: wrap;
    gap: 8px;
  }
  .s-icon {
    top: 11px;
  }
  .s-input {
    flex: 1 1 100%;
    font-size: 16px;
  }
  .search-wrap .btn {
    flex: 1 1 auto;
    height: 36px;
  }
  .filters-row {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 7px;
  }
  .filters-row .select {
    min-width: 0;
    width: 100%;
    height: 34px;
    font-size: 13px;
  }
  /* Mobile Personal Library: compact image-free list layout */
  .lib-grid {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .doc-card {
    border-radius: 11px;
    transform: none !important;
  }
  .cover-box {
    display: none;
  }
  .card-chk {
    top: 13px;
    left: 11px;
    width: 18px;
    height: 18px;
  }
  .card-body {
    padding: 11px 12px 8px 37px;
    gap: 4px;
  }
  .card-title {
    white-space: normal;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    line-height: 1.38;
    font-size: 14px;
  }
  .card-meta-line {
    white-space: normal;
    font-size: 12px;
    line-height: 1.45;
  }
  .card-notes {
    font-size: 12px;
  }
  .card-foot {
    padding: 7px 10px 8px;
    flex-wrap: wrap;
    gap: 6px;
  }
  .cat-txt {
    font-size: 11.5px;
    max-width: 120px;
  }
  .foot-btns {
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 5px;
  }
  .btn-sm {
    height: 28px;
    padding: 0 9px;
    font-size: 12px;
  }
  .edit-modal {
    max-height: 90dvh;
    overflow-y: auto;
  }
}
</style>
