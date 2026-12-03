<template>
  <main class="home">
    <div class="hero">
      <h1>文澜智析 · 多语种文档智能解析</h1>

      <div
        class="dropcard"
        :class="{ drag: dragging }"
        @dragover.prevent="dragging = true"
        @dragleave.prevent="dragging = false"
        @drop.prevent="onDrop"
        @click="pickFiles"
      >
        <input
          ref="inputRef"
          type="file"
          multiple
          accept=".pdf,.png,.jpg,.jpeg,.webp,.bmp,.tif,.tiff,.docx,.doc"
          hidden
          @change="onFileChange"
        />

        <div class="upload-icon">
          <Icon name="upload" :size="28" />
        </div>

        <div class="drop-title">
          {{ store.uploading ? '正在上传并分发解析...' : '点击或拖拽文档至此开始解析' }}
        </div>

        <div class="format-line">支持 PDF · 图片 · Word 多语种混排</div>

        <div class="controls-row" @click.stop>
          <select v-model="store.preprocessMode" class="select" aria-label="预处理模式">
            <option value="auto">预处理：自动判定</option>
            <option value="photo">预处理：拍摄图矫正</option>
            <option value="scan">预处理：扫描件增强</option>
            <option value="electronic">预处理：电子版渲染</option>
            <option value="none">预处理：保留原图</option>
          </select>

          <button class="btn btn-primary" :disabled="store.uploading" @click="pickFiles">
            <Icon name="plus" :size="18" />
            选择多份文档
          </button>
        </div>
      </div>

      <section v-if="recentDocs.length" class="recent-section">
        <div class="recent-head">
          <h2>最近解析文档</h2>
          <div style="display:flex;gap:10px;align-items:center;">
            <button class="btn" @click="store.openLibrary()">
              <Icon name="library" :size="18" />
              进入个人图书馆
            </button>
            <button
              v-if="store.selectedIds.length"
              class="btn btn-primary"
              @click="store.openExport(store.selectedIds)"
            >
              <Icon name="download" :size="18" />
              批量导出（{{ store.selectedIds.length }}）
            </button>
          </div>
        </div>

        <div class="doc-grid">
          <article
            v-for="doc in recentDocs"
            :key="doc.id"
            class="doc-tile"
            @click="store.openDocument(doc.id)"
          >
            <div class="tile-top">
              <Icon name="file" :size="20" class="tile-icon" />
              <span class="tile-name" :title="doc.filename">{{ doc.filename }}</span>
            </div>
            <div class="tile-meta-line">
              <span>{{ doc.page_count }} 页</span>
              <span v-if="doc.languages.length"> · {{ doc.languages[0].name }}</span>
              <span v-else> · {{ STATUS_ZH[doc.status] || doc.status }}</span>
            </div>
            <div v-if="doc.status === 'processing' || doc.status === 'queued'" class="progress">
              <i :style="{ width: `${doc.progress}%` }" />
            </div>
          </article>
        </div>
      </section>
    </div>
  </main>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import { useOcrStore } from '@/stores/ocrStore'
import { STATUS_ZH } from '@/types/ocr'

const store = useOcrStore()
const inputRef = ref<HTMLInputElement | null>(null)
const dragging = ref(false)

const recentDocs = computed(() => store.documents.slice(0, 9))

function pickFiles() {
  inputRef.value?.click()
}

function onFileChange(ev: Event) {
  const target = ev.target as HTMLInputElement
  if (target.files?.length) {
    store.uploadFiles(Array.from(target.files))
  }
  target.value = ''
}

function onDrop(ev: DragEvent) {
  dragging.value = false
  if (ev.dataTransfer?.files?.length) {
    store.uploadFiles(Array.from(ev.dataTransfer.files))
  }
}
</script>

<style scoped>
.home {
  flex: 1;
  min-width: 0;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-start;
  padding: clamp(28px, 6vh, 68px) clamp(16px, 4vw, 48px) 40px;
  background:
    radial-gradient(60% 55% at 18% 22%, rgba(52, 86, 209, 0.14) 0%, rgba(52, 86, 209, 0) 70%),
    radial-gradient(50% 55% at 86% 24%, rgba(56, 139, 253, 0.13) 0%, rgba(56, 139, 253, 0) 72%),
    linear-gradient(180deg, #f3f7ff 0%, #f5f6f8 65%, #f5f6f8 100%);
}

.hero {
  width: 100%;
  max-width: 980px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 28px;
}

.hero h1 {
  text-align: center;
  background: linear-gradient(90deg, #1b4be0 0%, #3456d1 52%, #5c4de1 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}

.dropcard {
  width: 100%;
  max-width: 780px;
  padding: 40px 30px;
  border: 1.5px dashed var(--c-border-strong);
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.92);
  backdrop-filter: blur(10px);
  box-shadow: var(--shadow-md);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 18px;
  cursor: pointer;
  transition: border-color 0.22s var(--ease), background-color 0.22s var(--ease),
    transform 0.22s var(--ease), box-shadow 0.22s var(--ease);
}

.dropcard:hover,
.dropcard.drag {
  border-color: var(--c-accent);
  background: rgba(255, 255, 255, 0.99);
  transform: translateY(-2px);
  box-shadow: 0 14px 36px rgba(49, 81, 216, 0.12);
}

.upload-icon {
  width: 56px;
  height: 56px;
  border-radius: 14px;
  background: linear-gradient(135deg, var(--c-accent), #4f66ea);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 6px 16px rgba(49, 81, 216, 0.24);
}

.drop-title {
  font-size: var(--fs-h2);
  font-weight: 700;
  color: var(--c-text);
  text-align: center;
}

.format-line {
  color: var(--c-text-2);
  text-align: center;
}

.controls-row {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-top: 4px;
}

.recent-section {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.recent-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.doc-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 12px;
}

.doc-tile {
  padding: 16px 18px;
  border-radius: 12px;
  border: 1px solid var(--c-border);
  background: rgba(255, 255, 255, 0.95);
  box-shadow: var(--shadow-sm);
  display: flex;
  flex-direction: column;
  gap: 10px;
  cursor: pointer;
  transition: border-color 0.2s var(--ease), box-shadow 0.2s var(--ease), transform 0.2s var(--ease);
}

.doc-tile:hover {
  border-color: var(--c-accent-line);
  box-shadow: var(--shadow-md);
  transform: translateY(-2px);
}

.tile-top {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.tile-icon {
  color: var(--c-accent);
  flex-shrink: 0;
}

.tile-name {
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.tile-meta-line {
  color: var(--c-text-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
