<template>
  <div v-if="store.exportModalOpen" class="modal-backdrop" @click.self="close">
    <div class="modal-card panel">
      <div class="panel-header">
        <h2>文档导出（{{ store.exportTargetIds.length }} 份）</h2>
        <button class="btn" @click="close">关闭</button>
      </div>

      <div class="modal-body">
        <div class="section-block">
          <h3>排版方式</h3>
          <div class="layout-choices">
            <button
              type="button"
              class="layout-card"
              :class="{ selected: layout === 'original' }"
              @click="layout = 'original'"
            >
              <span class="layout-card-title">对照原稿排版</span>
              <span class="badge badge-indigo">保留原页结构与区块对照</span>
            </button>
            <button
              type="button"
              class="layout-card"
              :class="{ selected: layout === 'reading' }"
              @click="layout = 'reading'"
            >
              <span class="layout-card-title">阅读习惯排版</span>
              <span class="badge badge-jade">流式衬线编排与规范标题</span>
            </button>
          </div>
        </div>

        <div class="section-block">
          <h3>导出格式</h3>
          <div class="format-grid">
            <button
              v-for="item in formats"
              :key="item.value"
              type="button"
              class="btn"
              :class="{ 'btn-active': format === item.value }"
              @click="format = item.value"
            >
              {{ item.label }}
            </button>
          </div>
        </div>

        <div class="section-block options-row">
          <label class="toggle-label">
            <input v-model="includeLanguageTags" type="checkbox" />
            <span>导出文档标注语种</span>
          </label>
          <label v-if="layout === 'original'" class="toggle-label">
            <input v-model="includeOriginalImages" type="checkbox" />
            <span>嵌入原稿页面对照图</span>
          </label>
        </div>

        <div v-if="exportError" class="badge badge-danger">{{ exportError }}</div>
      </div>

      <div class="modal-footer">
        <button class="btn" @click="close">取消</button>
        <button class="btn btn-seal" :disabled="downloading" @click="confirmExport">
          {{ downloading ? '生成中...' : '保存至本地' }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { ocrApi } from '@/api/client'
import { useOcrStore } from '@/stores/ocrStore'
import type { ExportFormat, ExportLayout } from '@/types/ocr'

const store = useOcrStore()
const layout = ref<ExportLayout>('reading')
const format = ref<ExportFormat>('docx')
const includeLanguageTags = ref(true)
const includeOriginalImages = ref(true)
const downloading = ref(false)
const exportError = ref('')

const formats: Array<{ value: ExportFormat; label: string }> = [
  { value: 'docx', label: 'Word (.docx)' },
  { value: 'pdf', label: 'PDF (.pdf)' },
  { value: 'html', label: '网页 (.html)' },
  { value: 'md', label: 'Markdown (.md)' },
  { value: 'txt', label: '纯文本 (.txt)' },
  { value: 'json', label: '结构化 (.json)' },
]

function close() {
  store.exportModalOpen = false
  exportError.value = ''
}

async function confirmExport() {
  const ids = store.exportTargetIds
  if (!ids.length) return
  downloading.value = true
  exportError.value = ''

  try {
    if (ids.length === 1) {
      const url = ocrApi.getDocumentExportUrl(
        ids[0],
        format.value,
        layout.value,
        includeLanguageTags.value,
        includeOriginalImages.value
      )
      const a = document.createElement('a')
      a.href = url
      a.download = ''
      document.body.appendChild(a)
      a.click()
      a.remove()
      close()
    } else {
      const blob = await ocrApi.exportBatchZip({
        document_ids: ids,
        format: format.value,
        layout: layout.value,
        include_language_tags: includeLanguageTags.value,
        include_original_images: includeOriginalImages.value,
      })
      const blobUrl = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = blobUrl
      a.download = `批量导出_${layout.value === 'original' ? '对照原稿' : '阅读排版'}_${format.value}.zip`
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(blobUrl)
      close()
    }
  } catch (err: any) {
    exportError.value = err?.message || '导出失败'
  } finally {
    downloading.value = false
  }
}
</script>

<style scoped>
.modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(28, 25, 23, 0.55);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  z-index: 1000;
}

.modal-card {
  width: 100%;
  max-width: 720px;
  box-shadow: var(--shadow-modal);
}

.modal-body {
  padding: 22px 24px;
  display: flex;
  flex-direction: column;
  gap: 22px;
}

.section-block {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.layout-choices {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
}

.layout-card {
  padding: 18px 16px;
  border: 2px solid var(--border-strong);
  border-radius: var(--radius-md);
  background: var(--bg-elevated);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 10px;
  text-align: left;
}

.layout-card.selected {
  border-color: var(--accent-indigo);
  background: var(--accent-indigo-soft);
}

.layout-card-title {
  font-size: 16pt;
  font-weight: 700;
  color: var(--ink-primary);
}

.format-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
}

.options-row {
  flex-direction: row;
  flex-wrap: wrap;
  gap: 22px;
}

.toggle-label {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
  font-weight: 600;
}

.toggle-label input {
  width: 20px;
  height: 20px;
}

.modal-footer {
  padding: 16px 24px;
  border-top: 1px solid var(--border-main);
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  background: var(--bg-elevated);
  border-radius: 0 0 var(--radius-md) var(--radius-md);
}
</style>
