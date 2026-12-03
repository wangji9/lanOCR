<template>
  <div v-if="store.exportOpen" class="backdrop" @click.self="close">
    <div class="modal">
      <div class="modal-head">
        <h2>导出文档（{{ store.exportTargetIds.length }} 份）</h2>
        <button class="icon-btn" @click="close">
          <Icon name="close" :size="20" />
        </button>
      </div>

      <div class="modal-body">
        <div class="field-group">
          <h3>排版方式</h3>
          <div class="layout-grid">
            <button
              type="button"
              class="choice-card"
              :class="{ on: layout === 'original' }"
              @click="layout = 'original'"
            >
              <span class="choice-title">对照原稿排版</span>
              <span class="chip">保留原页区块与对照图</span>
            </button>
            <button
              type="button"
              class="choice-card"
              :class="{ on: layout === 'reading' }"
              @click="layout = 'reading'"
            >
              <span class="choice-title">阅读习惯排版</span>
              <span class="chip">流式衬线编排与规范标题</span>
            </button>
          </div>
        </div>

        <div class="field-group">
          <h3>导出格式</h3>
          <div class="format-grid">
            <button
              v-for="item in formats"
              :key="item.value"
              type="button"
              class="btn"
              :class="{ 'btn-primary': format === item.value }"
              @click="format = item.value"
            >
              {{ item.label }}
            </button>
          </div>
        </div>

        <div class="checks-row">
          <label class="toggle">
            <input v-model="includeLanguageTags" type="checkbox" />
            <span>标注识别语种</span>
          </label>
          <label v-if="layout === 'original'" class="toggle">
            <input v-model="includeOriginalImages" type="checkbox" />
            <span>嵌入原稿对照图</span>
          </label>
        </div>

        <div v-if="error" class="err-msg">{{ error }}</div>
      </div>

      <div class="modal-foot">
        <button class="btn" @click="close">取消</button>
        <button class="btn btn-primary" :disabled="downloading" @click="confirm">
          {{ downloading ? '生成中...' : '保存至本地' }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import Icon from './Icon.vue'
import { ocrApi } from '@/api/client'
import { useOcrStore } from '@/stores/ocrStore'
import type { ExportFormat, ExportLayout } from '@/types/ocr'

const store = useOcrStore()
const layout = ref<ExportLayout>('reading')
const format = ref<ExportFormat>('docx')
const includeLanguageTags = ref(true)
const includeOriginalImages = ref(true)
const downloading = ref(false)
const error = ref('')

const formats: Array<{ value: ExportFormat; label: string }> = [
  { value: 'docx', label: 'Word (.docx)' },
  { value: 'pdf', label: 'PDF (.pdf)' },
  { value: 'html', label: '网页 (.html)' },
  { value: 'md', label: 'Markdown (.md)' },
  { value: 'txt', label: '纯文本 (.txt)' },
  { value: 'json', label: '结构化 (.json)' },
]

function close() {
  store.exportOpen = false
  error.value = ''
}

async function confirm() {
  const ids = store.exportTargetIds
  if (!ids.length) return
  downloading.value = true
  error.value = ''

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
    error.value = err?.message || '导出失败'
  } finally {
    downloading.value = false
  }
}
</script>

<style scoped>
.backdrop {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  z-index: 100;
}

.modal {
  width: 100%;
  max-width: 660px;
  background: var(--c-panel);
  border-radius: 10px;
  border: 1px solid var(--c-border);
  box-shadow: 0 20px 48px rgba(0, 0, 0, 0.18);
  overflow: hidden;
}

.modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 20px;
  border-bottom: 1px solid var(--c-border);
}

.modal-body {
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.field-group {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.layout-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.choice-card {
  padding: 16px;
  border: 1.5px solid var(--c-border-strong);
  border-radius: 8px;
  background: var(--c-bg);
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
  cursor: pointer;
  text-align: left;
}
.choice-card.on {
  border-color: var(--c-accent);
  background: var(--c-accent-soft);
}
.choice-title {
  font-size: var(--fs-h2);
  font-weight: 700;
}

.format-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
}

.checks-row {
  display: flex;
  flex-wrap: wrap;
  gap: 20px;
}
.toggle {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}
.toggle input {
  width: 18px;
  height: 18px;
}

.err-msg {
  color: var(--c-danger);
}

.modal-foot {
  padding: 14px 20px;
  border-top: 1px solid var(--c-border);
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  background: var(--c-bg);
}

@media (max-width: 600px) {
  .layout-grid,
  .format-grid {
    grid-template-columns: 1fr;
  }
}
</style>
