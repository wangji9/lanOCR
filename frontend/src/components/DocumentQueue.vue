<template>
  <aside class="panel queue-panel">
    <div class="panel-header">
      <h2>文档队列</h2>
      <div class="queue-header-actions">
        <button
          v-if="store.selectedDocIds.length > 0"
          class="btn btn-seal"
          @click="store.openExportFor(store.selectedDocIds)"
        >
          批量导出（{{ store.selectedDocIds.length }}）
        </button>
      </div>
    </div>

    <div v-if="store.overallStats.total > 0" class="overall-progress-box">
      <div class="progress-row">
        <span>总进度 {{ store.overallStats.progress }}%</span>
        <span>已完成 {{ store.overallStats.completed }} / {{ store.overallStats.total }}</span>
      </div>
      <div class="progress-track">
        <div
          class="progress-fill"
          :class="{ done: store.overallStats.progress >= 100 && store.overallStats.failed === 0 }"
          :style="{ width: `${store.overallStats.progress}%` }"
        />
      </div>
    </div>

    <div class="filter-bar">
      <input
        v-model="store.searchQuery"
        type="text"
        class="field-input filter-search"
        placeholder="检索文件名或分类"
        aria-label="检索文档"
      />
      <div class="filter-selects">
        <select v-model="store.statusFilter" class="field-select" aria-label="状态筛选">
          <option value="">全部状态</option>
          <option value="processing">识别中</option>
          <option value="completed">已完成</option>
          <option value="queued">排队中</option>
          <option value="failed">失败</option>
        </select>

        <select v-model="store.languageFilter" class="field-select" aria-label="语种筛选">
          <option value="">全部语种</option>
          <option
            v-for="lang in store.availableLanguages"
            :key="lang.code"
            :value="lang.code"
          >
            {{ lang.name }}
          </option>
        </select>
      </div>
    </div>

    <div class="doc-list">
      <div v-if="store.filteredDocuments.length === 0" class="empty-queue">
        暂无文档
      </div>

      <article
        v-for="doc in store.filteredDocuments"
        :key="doc.id"
        class="doc-card"
        :class="{ active: store.activeDocument?.id === doc.id }"
        @click="store.selectDocument(doc.id)"
      >
        <div class="doc-card-top">
          <label class="doc-checkbox" @click.stop>
            <input
              type="checkbox"
              :checked="store.selectedDocIds.includes(doc.id)"
              @change="store.toggleDocSelection(doc.id)"
            />
          </label>
          <h3 class="doc-title" :title="doc.filename">{{ doc.filename }}</h3>
        </div>

        <div class="doc-badges">
          <span class="badge" :class="statusClass(doc.status)">
            {{ STATUS_ZH[doc.status] || doc.status }}
          </span>
          <span class="badge">{{ QUALITY_ZH[doc.detected_quality] || '待检测' }}</span>
          <span v-if="doc.page_count > 0" class="badge">
            {{ doc.processed_pages }}/{{ doc.page_count }} 页
          </span>
          <span
            v-for="lang in doc.languages.slice(0, 2)"
            :key="lang.code"
            class="badge badge-seal"
          >
            {{ lang.name }}
          </span>
        </div>

        <div class="doc-progress">
          <div class="progress-row">
            <span>{{ doc.stage }}</span>
            <span>{{ Math.round(doc.progress) }}%</span>
          </div>
          <div class="progress-track">
            <div
              class="progress-fill"
              :class="{
                done: doc.status === 'completed',
                failed: doc.status === 'failed',
              }"
              :style="{ width: `${Math.min(100, Math.max(0, doc.progress))}%` }"
            />
          </div>
        </div>

        <div class="doc-actions" @click.stop>
          <button
            v-if="doc.status === 'completed'"
            class="btn btn-primary"
            @click="store.openExportFor([doc.id])"
          >
            导出
          </button>
          <button
            class="btn"
            :disabled="doc.status === 'processing'"
            @click="store.reprocessDocument(doc.id)"
          >
            重识
          </button>
          <button class="btn btn-danger" @click="store.deleteDocument(doc.id)">
            删除
          </button>
        </div>
      </article>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { useOcrStore } from '@/stores/ocrStore'
import { QUALITY_ZH, STATUS_ZH } from '@/types/ocr'

const store = useOcrStore()

function statusClass(status: string) {
  if (status === 'completed') return 'badge-jade'
  if (status === 'processing') return 'badge-indigo'
  if (status === 'failed') return 'badge-danger'
  return 'badge-amber'
}
</script>

<style scoped>
.queue-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 680px;
}

.queue-header-actions {
  display: flex;
  gap: 8px;
}

.overall-progress-box {
  padding: 14px 18px;
  border-bottom: 1px solid var(--border-main);
  background: var(--bg-elevated);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.progress-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: var(--font-min);
  font-weight: 600;
}

.filter-bar {
  padding: 14px 18px;
  border-bottom: 1px solid var(--border-main);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.filter-search {
  width: 100%;
}

.filter-selects {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.doc-list {
  flex: 1;
  overflow-y: auto;
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.empty-queue {
  padding: 36px 16px;
  text-align: center;
  color: var(--ink-muted);
  font-size: 16pt;
}

.doc-card {
  padding: 14px 16px;
  border: 1px solid var(--border-main);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 10px;
  transition: border-color 0.16s ease, background-color 0.16s ease;
}

.doc-card:hover {
  border-color: var(--accent-indigo);
}

.doc-card.active {
  border-color: var(--accent-indigo);
  border-width: 2px;
  background: var(--accent-indigo-soft);
}

.doc-card-top {
  display: flex;
  align-items: center;
  gap: 10px;
}

.doc-checkbox input {
  width: 20px;
  height: 20px;
  cursor: pointer;
}

.doc-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
}

.doc-badges {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.doc-progress {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.doc-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
</style>
