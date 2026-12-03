<template>
  <aside class="sidenav" :class="{ open: store.sidebarOpen }">
    <div class="top">
      <button class="btn btn-primary btn-block nav-cta" @click="store.goHome()">
        <Icon name="plus" :size="18" />
        新建文档解析
      </button>

      <div class="nav-group">
        <button class="btn btn-block nav-btn" :class="{ on: store.view === 'library' }" @click="store.openLibrary()">
          <Icon name="library" :size="18" />
          <span class="nav-lbl">个人图书馆</span>
          <span class="nav-count">{{ store.documents.length }}</span>
        </button>

        <button class="btn btn-block nav-btn" :class="{ on: store.view === 'settings' }" @click="store.openSettings()">
          <Icon name="sliders" :size="18" />
          <span class="nav-lbl">模型与显存设置</span>
        </button>
      </div>
    </div>

    <!-- Contextual Page & Outline Navigator when reading inside Workspace -->
    <div v-if="store.view === 'workspace' && store.activeDocument && store.activeDocument.pages.length > 1" class="outline-box">
      <div class="sub-head">
        <h3>当前文档页码导航</h3>
        <span class="sub-cnt">{{ store.activePageIndex + 1 }}/{{ store.activeDocument.pages.length }}</span>
      </div>
      <div class="page-pills">
        <button
          v-for="p in store.activeDocument.pages"
          :key="p.id"
          class="page-num-btn"
          :class="{ on: p.page_index === store.activePageIndex }"
          @click="store.activePageIndex = p.page_index"
        >
          {{ p.page_index + 1 }}
        </button>
      </div>
    </div>

    <!-- Quick Collection Filters -->
    <div class="quick-filters">
      <button
        v-for="f in filterTabs"
        :key="f.key"
        class="qf-btn"
        :class="{ on: store.sidebarFilter === f.key }"
        @click="store.sidebarFilter = f.key"
      >
        {{ f.label }}
      </button>
    </div>

    <div class="section-head">
      <h3>最近文档</h3>
      <button
        v-if="store.selectedIds.length"
        class="btn btn-primary mini-export"
        @click="store.openExport(store.selectedIds)"
      >
        导出({{ store.selectedIds.length }})
      </button>
    </div>

    <div class="search">
      <Icon name="search" :size="17" class="search-icon" />
      <input v-model="store.sidebarSearch" class="input search-input" placeholder="筛选文档名称..." />
    </div>

    <ul class="list">
      <li v-if="!store.filteredSidebarDocs.length" class="empty">暂无匹配文档</li>
      <li
        v-for="doc in store.filteredSidebarDocs"
        :key="doc.id"
        class="item"
        :class="{ active: store.activeDocument?.id === doc.id && store.view === 'workspace' }"
        @click="store.openDocument(doc.id)"
      >
        <input
          type="checkbox"
          class="check"
          :class="{ shown: store.selectedIds.length > 0 }"
          :checked="store.selectedIds.includes(doc.id)"
          @click.stop
          @change="store.toggleSelected(doc.id)"
        />
        <span class="st-dot" :class="statusClass(doc)" />
        <div class="item-main">
          <div class="item-name" :title="doc.filename">{{ doc.filename }}</div>
          <div class="item-meta">
            <template v-if="doc.status === 'processing' || doc.status === 'queued'">
              <div class="progress item-progress"><i :style="{ width: `${doc.progress}%` }" /></div>
              <span>{{ Math.round(doc.progress) }}%</span>
            </template>
            <span v-else-if="doc.status === 'failed'" class="failed">解析失败</span>
            <span v-else>
              {{ doc.page_count }}页<template v-if="doc.languages.length"> · {{ doc.languages[0].name }}</template>
            </span>
          </div>
        </div>
        <button class="icon-btn del" title="删除文档" @click.stop="store.removeDocument(doc.id)">
          <Icon name="trash" :size="17" />
        </button>
      </li>
    </ul>
  </aside>
  <div v-if="store.sidebarOpen" class="scrim" @click="store.sidebarOpen = false" />
</template>

<script setup lang="ts">
import Icon from './Icon.vue'
import { useOcrStore } from '@/stores/ocrStore'
import type { DocumentSummary } from '@/types/ocr'

const store = useOcrStore()

const filterTabs: Array<{ key: 'all' | 'processing' | 'translated' | 'figures'; label: string }> = [
  { key: 'all', label: '全部' },
  { key: 'translated', label: '已译' },
  { key: 'figures', label: '含图' },
  { key: 'processing', label: '处理中' },
]

function statusClass(doc: DocumentSummary): string {
  if (doc.status === 'failed') return 'err'
  if (doc.status === 'processing' || doc.status === 'queued') return 'busy'
  if (doc.translation_status === 'completed') return 'ok-trans'
  return 'ok'
}
</script>

<style scoped>
.sidenav {
  width: var(--sidebar-w);
  flex-shrink: 0;
  display: none;
  flex-direction: column;
  min-height: 0;
  background: var(--c-panel);
  border-right: 1px solid var(--c-border);
}
.sidenav.open {
  display: flex;
}

.top {
  padding: 14px 12px 8px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.nav-cta {
  height: 42px;
  font-weight: 700;
}

.nav-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.nav-btn {
  justify-content: flex-start;
  height: 40px;
  box-shadow: none;
}
.nav-btn.on {
  background: var(--c-accent-soft);
  border-color: var(--c-accent-line);
  color: var(--c-accent);
  font-weight: 700;
}
.nav-lbl {
  flex: 1;
  text-align: left;
}
.nav-count {
  padding: 1px 8px;
  border-radius: 999px;
  background: var(--c-bg);
  color: var(--c-text-2);
}

.outline-box {
  margin: 4px 12px 6px;
  padding: 10px;
  border-radius: 10px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.sub-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.sub-cnt {
  color: var(--c-accent);
  font-weight: 700;
}
.page-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  max-height: 92px;
  overflow-y: auto;
}
.page-num-btn {
  min-width: 32px;
  height: 28px;
  padding: 0 6px;
  border-radius: 6px;
  border: 1px solid var(--c-border);
  background: var(--c-panel);
  cursor: pointer;
}
.page-num-btn.on {
  background: var(--c-accent);
  border-color: var(--c-accent);
  color: #fff;
  font-weight: 700;
}

.quick-filters {
  display: flex;
  gap: 4px;
  padding: 6px 12px 2px;
}
.qf-btn {
  flex: 1;
  height: 30px;
  border: none;
  border-radius: 7px;
  background: var(--c-bg);
  color: var(--c-text-2);
  cursor: pointer;
  white-space: nowrap;
}
.qf-btn.on {
  background: var(--c-accent-soft);
  color: var(--c-accent);
  font-weight: 700;
}

.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 40px;
  padding: 0 12px 0 14px;
}
.section-head h3 {
  color: var(--c-text-2);
}
.mini-export {
  height: 30px;
  padding: 0 10px;
}

.search {
  position: relative;
  padding: 0 12px 8px;
}
.search-icon {
  position: absolute;
  left: 24px;
  top: 10px;
  color: var(--c-text-3);
}
.search-input {
  width: 100%;
  height: 36px;
  padding-left: 36px;
}

.list {
  list-style: none;
  margin: 0;
  padding: 4px 8px 16px;
  overflow-y: auto;
  flex: 1;
}

.empty {
  padding: 24px 8px;
  text-align: center;
  color: var(--c-text-3);
}

.item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 8px;
  border-radius: var(--radius);
  cursor: pointer;
  transition: background-color 0.16s var(--ease);
}
.item:hover {
  background: var(--c-hover);
}
.item.active {
  background: var(--c-accent-soft);
}
.item.active .item-name {
  color: var(--c-accent);
  font-weight: 700;
}

.st-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
  background: #2f9e44;
}
.st-dot.ok-trans {
  background: var(--c-accent);
}
.st-dot.busy {
  background: #f59f00;
}
.st-dot.err {
  background: var(--c-danger);
}

.check {
  width: 16px;
  height: 16px;
  margin: 0;
  flex-shrink: 0;
  display: none;
}
.item:hover .check,
.check.shown {
  display: block;
}

.item-main {
  flex: 1;
  min-width: 0;
}
.item-name {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.item-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--c-text-3);
}
.item-progress {
  flex: 1;
}
.failed {
  color: var(--c-danger);
}

.del {
  visibility: hidden;
}
.item:hover .del {
  visibility: visible;
}

.scrim {
  display: none;
}

@media (max-width: 1099px) {
  .sidenav.open {
    position: fixed;
    top: var(--header-h);
    bottom: 0;
    left: 0;
    z-index: 40;
    box-shadow: 4px 0 16px rgba(0, 0, 0, 0.12);
  }
  .scrim {
    display: block;
    position: fixed;
    inset: var(--header-h) 0 0 0;
    background: rgba(15, 23, 42, 0.25);
    z-index: 30;
  }
}
</style>
