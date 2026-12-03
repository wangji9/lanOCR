<template>
  <div class="workspace-wrapper">
    <section v-if="!doc" class="panel empty-workspace">
      <h2>原文对照与识别工作台</h2>
    </section>

    <template v-else>
      <!-- Document Top Action & Language Distribution Bar -->
      <section class="panel doc-summary-bar">
        <div class="doc-summary-top">
          <div class="doc-heading-group">
            <h2>{{ doc.filename }}</h2>
            <span class="badge" :class="statusClass(doc.status)">
              {{ STATUS_ZH[doc.status] || doc.status }}
            </span>
            <span class="badge">{{ QUALITY_ZH[doc.detected_quality] || '待检测' }}</span>
            <span v-if="doc.metrics?.elapsed_seconds" class="badge">
              耗时 {{ doc.metrics.elapsed_seconds }}s
            </span>
          </div>

          <div class="doc-summary-controls">
            <button
              class="btn"
              :class="{ 'btn-active': splitLayout === 'split' }"
              @click="splitLayout = 'split'"
            >
              双栏对照
            </button>
            <button
              class="btn"
              :class="{ 'btn-active': splitLayout === 'original' }"
              @click="splitLayout = 'original'"
            >
              仅看原文
            </button>
            <button
              class="btn"
              :class="{ 'btn-active': splitLayout === 'result' }"
              @click="splitLayout = 'result'"
            >
              仅看结果
            </button>
            <button
              class="btn btn-seal"
              :disabled="doc.status !== 'completed'"
              @click="store.openExportFor([doc.id])"
            >
              导出本地文档
            </button>
          </div>
        </div>

        <!-- Live Progress when Processing -->
        <div v-if="doc.status === 'processing' || doc.status === 'queued'" class="live-progress">
          <div class="progress-row">
            <span>{{ doc.stage }}</span>
            <span>
              {{ doc.processed_pages }}/{{ doc.page_count || '?' }} 页 · {{ Math.round(doc.progress) }}%
            </span>
          </div>
          <div class="progress-track">
            <div class="progress-fill" :style="{ width: `${doc.progress}%` }" />
          </div>
        </div>

        <!-- Detected Multilingual Annotation Strip -->
        <div v-if="doc.languages.length > 0" class="lang-distribution">
          <div class="lang-badges-row">
            <span class="lang-heading">语种识别</span>
            <span
              v-for="(lang, idx) in doc.languages"
              :key="lang.code"
              class="badge"
              :class="idx === 0 ? 'badge-seal' : 'badge-indigo'"
            >
              {{ lang.name }}
              <template v-if="lang.native && lang.native !== lang.name">
                （{{ lang.native }}）
              </template>
              {{ Math.round(lang.ratio * 100) }}%
            </span>
          </div>
          <div class="lang-bar">
            <div
              v-for="(lang, idx) in doc.languages"
              :key="lang.code"
              class="lang-segment"
              :style="{
                width: `${Math.max(4, lang.ratio * 100)}%`,
                backgroundColor: langSegmentColor(idx),
              }"
            />
          </div>
        </div>

        <!-- Page Switcher -->
        <div v-if="doc.pages.length > 0" class="page-nav-bar">
          <button
            class="btn"
            :disabled="store.activePageIndex <= 0"
            @click="store.activePageIndex--"
          >
            上一页
          </button>
          <select
            v-model.number="store.activePageIndex"
            class="field-select"
            aria-label="页码选择"
          >
            <option
              v-for="p in doc.pages"
              :key="p.id"
              :value="p.page_index"
            >
              第 {{ p.page_index + 1 }} / {{ doc.pages.length }} 页（{{ p.blocks.length }} 区块）
            </option>
          </select>
          <button
            class="btn"
            :disabled="store.activePageIndex >= doc.pages.length - 1"
            @click="store.activePageIndex++"
          >
            下一页
          </button>
        </div>
      </section>

      <!-- Side-by-Side Comparison Panes -->
      <div class="comparison-grid" :class="`layout-${splitLayout}`">
        <OriginalViewer v-if="splitLayout !== 'result'" />
        <OcrResultViewer v-if="splitLayout !== 'original'" />
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import OriginalViewer from './OriginalViewer.vue'
import OcrResultViewer from './OcrResultViewer.vue'
import { useOcrStore } from '@/stores/ocrStore'
import { QUALITY_ZH, STATUS_ZH } from '@/types/ocr'

const store = useOcrStore()
const splitLayout = ref<'split' | 'original' | 'result'>('split')

const doc = computed(() => store.activeDocument)

function statusClass(status: string) {
  if (status === 'completed') return 'badge-jade'
  if (status === 'processing') return 'badge-indigo'
  if (status === 'failed') return 'badge-danger'
  return 'badge-amber'
}

function langSegmentColor(idx: number): string {
  const colors = ['#9a3412', '#1e3a5f', '#166534', '#92400e', '#6b21a8']
  return colors[idx % colors.length]
}
</script>

<style scoped>
.workspace-wrapper {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}

.empty-workspace {
  min-height: 680px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.doc-summary-bar {
  padding: 16px 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.doc-summary-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
}

.doc-heading-group {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.doc-summary-controls {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.live-progress {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.progress-row {
  display: flex;
  justify-content: space-between;
  font-weight: 600;
}

.lang-distribution {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.lang-badges-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.lang-heading {
  font-weight: 700;
  color: var(--accent-indigo);
}

.lang-bar {
  width: 100%;
  height: 10px;
  border-radius: 999px;
  overflow: hidden;
  display: flex;
  background: var(--bg-subtle);
}

.lang-segment {
  height: 100%;
}

.page-nav-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.comparison-grid {
  display: grid;
  gap: 16px;
  min-height: 680px;
}

.layout-split {
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
}

.layout-original,
.layout-result {
  grid-template-columns: minmax(0, 1fr);
}

@media (max-width: 1200px) {
  .layout-split {
    grid-template-columns: 1fr;
  }
}
</style>
