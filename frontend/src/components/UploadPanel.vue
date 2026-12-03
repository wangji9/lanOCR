<template>
  <section class="panel upload-panel">
    <div class="panel-header">
      <h2>文档上传</h2>
      <div class="upload-controls">
        <select v-model="preprocessMode" class="field-select" aria-label="预处理模式">
          <option value="auto">预处理：自动判定</option>
          <option value="photo">预处理：拍摄图矫正增强</option>
          <option value="scan">预处理：扫描件纠偏去噪</option>
          <option value="electronic">预处理：电子版保真渲染</option>
          <option value="none">预处理：保留原图</option>
        </select>

        <input
          v-model="category"
          type="text"
          class="field-input category-input"
          placeholder="文档集分类"
          aria-label="文档集分类"
        />

        <button class="btn btn-primary" :disabled="store.uploading" @click="triggerPicker">
          {{ store.uploading ? '上传中...' : '选择多份文档' }}
        </button>
      </div>
    </div>

    <div
      class="dropzone"
      :class="{ dragging: isDragging }"
      @dragover.prevent="isDragging = true"
      @dragleave.prevent="isDragging = false"
      @drop.prevent="handleDrop"
      @click="triggerPicker"
    >
      <input
        ref="fileInputRef"
        type="file"
        multiple
        accept=".pdf,.png,.jpg,.jpeg,.webp,.bmp,.tif,.tiff,.docx,.doc"
        class="hidden-input"
        @change="handleFileSelect"
      />

      <div class="dropzone-content">
        <span class="dropzone-title">拖放或点击上传</span>
        <div class="format-badges">
          <span class="badge">PDF</span>
          <span class="badge">PNG / JPG / TIFF / WEBP</span>
          <span class="badge">Word (.docx / .doc)</span>
          <span class="badge badge-indigo">多文档并行识别</span>
        </div>
      </div>
    </div>

    <div v-if="pendingFiles.length > 0" class="staged-bar">
      <div class="staged-list">
        <span v-for="(file, idx) in pendingFiles" :key="file.name + idx" class="badge badge-indigo">
          {{ file.name }}
          <button type="button" class="chip-close" @click.stop="removePending(idx)">×</button>
        </span>
      </div>
      <div class="staged-actions">
        <button class="btn" @click="pendingFiles = []">清空</button>
        <button class="btn btn-seal" :disabled="store.uploading" @click="startBatchUpload">
          开始并行识别（{{ pendingFiles.length }} 份）
        </button>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useOcrStore } from '@/stores/ocrStore'
import type { PreprocessMode } from '@/types/ocr'

const store = useOcrStore()
const fileInputRef = ref<HTMLInputElement | null>(null)
const isDragging = ref(false)
const preprocessMode = ref<PreprocessMode>('auto')
const category = ref('默认文档集')
const pendingFiles = ref<File[]>([])

function triggerPicker() {
  fileInputRef.value?.click()
}

function addFiles(list: FileList | null) {
  if (!list || list.length === 0) return
  const added = Array.from(list)
  pendingFiles.value = [...pendingFiles.value, ...added]
}

function handleFileSelect(ev: Event) {
  const target = ev.target as HTMLInputElement
  addFiles(target.files)
  target.value = ''
}

function handleDrop(ev: DragEvent) {
  isDragging.value = false
  addFiles(ev.dataTransfer?.files || null)
}

function removePending(idx: number) {
  pendingFiles.value.splice(idx, 1)
}

async function startBatchUpload() {
  if (!pendingFiles.value.length) return
  const files = [...pendingFiles.value]
  pendingFiles.value = []
  await store.uploadFiles(files, preprocessMode.value, category.value || '默认文档集')
}
</script>

<style scoped>
.upload-panel {
  overflow: hidden;
}

.upload-controls {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.category-input {
  width: 180px;
}

.hidden-input {
  display: none;
}

.dropzone {
  padding: 20px 24px;
  border-top: 1px dashed transparent;
  background: var(--bg-panel);
  cursor: pointer;
  transition: background-color 0.18s ease, border-color 0.18s ease;
}

.dropzone:hover,
.dropzone.dragging {
  background: var(--accent-indigo-soft);
}

.dropzone-content {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  flex-wrap: wrap;
}

.dropzone-title {
  font-size: 16pt;
  font-weight: 700;
  color: var(--accent-indigo);
}

.format-badges {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.staged-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 14px 20px;
  border-top: 1px solid var(--border-main);
  background: var(--bg-elevated);
  flex-wrap: wrap;
}

.staged-list {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.staged-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.chip-close {
  border: none;
  background: transparent;
  color: var(--accent-indigo);
  cursor: pointer;
  padding: 0 4px;
  font-weight: 700;
  line-height: 1;
}
</style>
