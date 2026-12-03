<template>
  <main class="lib-view">
    <div class="lib-inner">
      <div class="lib-head">
        <h2>个人图书馆</h2>
        <div class="head-actions">
          <button
            v-if="store.selectedIds.length"
            class="btn btn-primary"
            @click="store.openExport(store.selectedIds)"
          >
            <Icon name="download" :size="18" />
            批量导出（{{ store.selectedIds.length }}）
          </button>
          <button class="btn" @click="store.goHome()">
            <Icon name="plus" :size="18" />
            上传新文档
          </button>
        </div>
      </div>

      <!-- Search + Language / Country / Time Period Filters -->
      <div class="filter-bar">
        <div class="search-wrap">
          <Icon name="search" :size="18" class="s-icon" />
          <input
            v-model="store.libQuery"
            class="input s-input"
            placeholder="全文检索文件名、OCR原文或中文译文关键词..."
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

      <!-- Full-text Search Hits when active -->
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
              <span class="chip">第 {{ hit.page_index + 1 }} 页</span>
              <span v-if="hit.country" class="chip">{{ hit.country }}</span>
            </div>
            <div class="hit-snippet">{{ hit.snippet }}</div>
            <div v-if="hit.translated_snippet && hit.translated_snippet !== hit.snippet" class="hit-trans">
              译文：{{ hit.translated_snippet }}
            </div>
          </article>
        </div>
      </section>

      <!-- Filtered Library Documents Grid -->
      <div class="lib-grid">
        <div v-if="!store.filteredLibraryDocs.length" class="empty-box">暂无符合条件的文档</div>

        <article
          v-for="doc in store.filteredLibraryDocs"
          :key="doc.id"
          class="doc-card"
          @click="store.openDocument(doc.id)"
        >
          <div class="card-head">
            <input
              type="checkbox"
              class="chk"
              :checked="store.selectedIds.includes(doc.id)"
              @click.stop
              @change="store.toggleSelected(doc.id)"
            />
            <span class="card-title" :title="doc.filename">{{ doc.filename }}</span>
          </div>

          <div class="card-meta-line">
            <span>{{ STATUS_ZH[doc.status] || doc.status }}</span>
            <span v-if="doc.country"> · {{ doc.country }}</span>
            <span v-if="doc.languages.length"> · {{ doc.languages[0].name }}</span>
            <span> · {{ doc.page_count }} 页</span>
            <span v-if="doc.translation_status === 'completed'" class="meta-ok"> · 已译中文</span>
          </div>

          <div class="card-foot" @click.stop>
            <span class="date-txt">{{ (doc.created_at || '').slice(0, 10) }}</span>
            <div class="foot-btns">
              <button class="btn" @click="store.openDocument(doc.id)">阅读</button>
              <button
                v-if="doc.status === 'completed'"
                class="btn"
                @click="store.openExport([doc.id])"
              >
                导出
              </button>
            </div>
          </div>
        </article>
      </div>
    </div>
  </main>
</template>

<script setup lang="ts">
import Icon from './Icon.vue'
import { useOcrStore } from '@/stores/ocrStore'
import { STATUS_ZH } from '@/types/ocr'

const store = useOcrStore()

function clearSearch() {
  store.libQuery = ''
  store.libSearchHits = []
}
</script>

<style scoped>
.lib-view {
  flex: 1;
  min-width: 0;
  min-height: 0;
  overflow-y: auto;
  background: var(--c-bg);
  padding: clamp(18px, 3vw, 32px);
}

.lib-inner {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 18px;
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
}

.filter-bar {
  padding: 16px;
  border-radius: 10px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.search-wrap {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.s-icon {
  position: absolute;
  left: 12px;
  color: var(--c-text-3);
  pointer-events: none;
}

.s-input {
  flex: 1;
  min-width: 220px;
  padding-left: 38px;
}

.filters-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.date-input {
  width: 170px;
}

.hits-panel {
  padding: 16px;
  border-radius: 10px;
  background: var(--c-panel);
  border: 1px solid var(--c-accent-line);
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
  border-radius: 8px;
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
.hit-trans {
  color: var(--c-text-2);
}

.lib-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(310px, 1fr));
  gap: 14px;
}

.empty-box {
  grid-column: 1 / -1;
  padding: 48px;
  text-align: center;
  color: var(--c-text-3);
}

.doc-card {
  padding: 18px;
  border-radius: 12px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  box-shadow: var(--shadow-sm);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 12px;
  transition: border-color 0.2s var(--ease), box-shadow 0.2s var(--ease), transform 0.2s var(--ease);
}
.doc-card:hover {
  border-color: var(--c-accent-line);
  box-shadow: var(--shadow-md);
  transform: translateY(-2px);
}

.card-head {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.chk {
  width: 18px;
  height: 18px;
  flex-shrink: 0;
}
.card-title {
  font-weight: 700;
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

.card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--c-border);
}
.date-txt {
  color: var(--c-text-3);
}
.foot-btns {
  display: flex;
  gap: 8px;
}
</style>
