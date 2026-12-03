<template>
  <aside class="sidenav" :class="{ open: store.sidebarOpen }">
    <div class="top">
      <button class="btn btn-block nav-btn" :class="{ on: store.view === 'home' }" @click="store.goHome()">
        <Icon name="plus" :size="18" />
        新建解析
      </button>
      <button class="btn btn-block nav-btn" :class="{ on: store.view === 'library' }" @click="store.openLibrary()">
        <Icon name="library" :size="18" />
        个人图书馆
      </button>
      <button class="btn btn-block nav-btn" :class="{ on: store.view === 'settings' }" @click="store.openSettings()">
        <Icon name="settings" :size="18" />
        系统设置
      </button>
    </div>

    <div class="section-head">
      <h3>最近文档</h3>
      <button
        v-if="store.selectedIds.length"
        class="icon-btn"
        title="批量导出"
        @click="store.openExport(store.selectedIds)"
      >
        <Icon name="download" :size="18" />
      </button>
    </div>

    <div class="search">
      <Icon name="search" :size="18" class="search-icon" />
      <input v-model="store.sidebarSearch" class="input search-input" placeholder="搜索文档" />
    </div>

    <ul class="list">
      <li v-if="!store.filteredSidebarDocs.length" class="empty">暂无文档</li>
      <li
        v-for="doc in store.filteredSidebarDocs"
        :key="doc.id"
        class="item"
        :class="{ active: store.activeDocument?.id === doc.id }"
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
        <div class="item-main">
          <div class="item-name" :title="doc.filename">{{ doc.filename }}</div>
          <div class="item-meta">
            <template v-if="doc.status === 'processing' || doc.status === 'queued'">
              <div class="progress item-progress"><i :style="{ width: `${doc.progress}%` }" /></div>
              <span>{{ Math.round(doc.progress) }}%</span>
            </template>
            <span v-else-if="doc.status === 'failed'" class="failed">解析失败</span>
            <span v-else>{{ formatTime(doc.created_at) }}</span>
          </div>
        </div>
        <button class="icon-btn del" title="删除" @click.stop="store.removeDocument(doc.id)">
          <Icon name="trash" :size="18" />
        </button>
      </li>
    </ul>
  </aside>
  <div v-if="store.sidebarOpen" class="scrim" @click="store.sidebarOpen = false" />
</template>

<script setup lang="ts">
import Icon from './Icon.vue'
import { useOcrStore } from '@/stores/ocrStore'

const store = useOcrStore()

function formatTime(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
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
  padding: 12px 12px 6px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.nav-btn {
  justify-content: flex-start;
  height: 40px;
}
.nav-btn.on {
  background: var(--c-accent-soft);
  border-color: transparent;
  color: var(--c-accent);
  font-weight: 600;
}

.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 44px;
  padding: 0 10px 0 16px;
}
.section-head h3 {
  color: var(--c-text-2);
}

.search {
  position: relative;
  padding: 0 14px 8px;
}
.search-icon {
  position: absolute;
  left: 26px;
  top: 10px;
  color: var(--c-text-3);
}
.search-input {
  width: 100%;
  padding-left: 38px;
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
  padding: 8px 6px 8px 10px;
  border-radius: var(--radius);
  cursor: pointer;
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

/* Narrow windows: sidebar becomes an overlay drawer */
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
