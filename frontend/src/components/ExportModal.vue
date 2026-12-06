<template>
  <div v-if="store.exportOpen" class="backdrop" @click.self="close">
    <div class="modal">
      <div class="modal-head">
        <h2>导出文档内容（{{ store.exportTargetIds.length }} 份）</h2>
        <button class="icon-btn" @click="close">
          <Icon name="close" :size="20" />
        </button>
      </div>

      <div class="modal-body">
        <div class="field-group">
          <h3>选择导出内容（每项各自生成独立文件）</h3>
          <div class="sec-grid">
            <label
              v-for="s in sectionOptions"
              :key="s.value"
              class="sec-card"
              :class="{ on: sections.includes(s.value) }"
            >
              <span class="sec-left">
                <input v-model="sections" type="checkbox" :value="s.value" />
                <span>{{ s.label }}</span>
              </span>
              <button
                v-if="store.exportTargetIds.length === 1"
                type="button"
                class="quick-dl"
                title="单独直接导出该项"
                @click.prevent.stop="quickExportSingle(s.value)"
              >
                直接导出
              </button>
            </label>
          </div>
        </div>

        <div class="field-group">
          <h3>排版方式</h3>
          <div class="layout-grid">
            <button
              type="button"
              class="choice-card"
              :class="{ on: layout === 'reading' }"
              @click="layout = 'reading'"
            >
              <span class="choice-title">阅读习惯排版</span>
              <span class="choice-sub">朴素衬线流式正文编排</span>
            </button>
            <button
              type="button"
              class="choice-card"
              :class="{ on: layout === 'original' }"
              @click="layout = 'original'"
            >
              <span class="choice-title">分页结构排版</span>
              <span class="choice-sub">按原文档页码分页输出</span>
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

        <div class="export-hint">
          {{
            store.exportTargetIds.length === 1 && sections.length === 1
              ? '单项目直接导出：将直接下载 1 个独立文件（不打包 ZIP）'
              : '多项独立打包导出：将为每个文档的每一项内容分别生成独立文件，打包为 ZIP 压缩包下载'
          }}
        </div>

        <div v-if="error" class="err-msg">{{ error }}</div>
      </div>

      <div class="modal-foot">
        <button class="btn" @click="close">取消</button>
        <button class="btn btn-primary" :disabled="downloading || !sections.length" @click="confirm">
          {{
            downloading
              ? '生成中...'
              : store.exportTargetIds.length === 1 && sections.length === 1
                ? '直接导出文件'
                : '打包 ZIP 导出'
          }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import Icon from './Icon.vue'
import { ocrApi } from '@/api/client'
import { useOcrStore } from '@/stores/ocrStore'
import type { ExportFormat, ExportLayout, ExportSection } from '@/types/ocr'

const store = useOcrStore()
const layout = ref<ExportLayout>('reading')
const format = ref<ExportFormat>('docx')
const sections = ref<ExportSection[]>(['ocr', 'translation', 'summary', 'chat'])

watch(
  () => store.exportOpen,
  (open) => {
    if (open) {
      sections.value = [...store.exportPresetSections]
    }
  }
)
const downloading = ref(false)
const error = ref('')

const sectionOptions: Array<{ value: ExportSection; label: string }> = [
  { value: 'ocr', label: 'OCR 原文' },
  { value: 'translation', label: '中文译文' },
  { value: 'summary', label: 'AI 总结摘要' },
  { value: 'chat', label: '智能问答记录' },
]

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

function triggerDirectDownload(docId: string, secList: ExportSection[]) {
  const url = ocrApi.getDocumentExportUrl(docId, format.value, layout.value, secList, false, false)
  const a = document.createElement('a')
  a.href = url
  a.download = ''
  document.body.appendChild(a)
  a.click()
  a.remove()
}

function quickExportSingle(sec: ExportSection) {
  const ids = store.exportTargetIds
  if (ids.length !== 1) return
  triggerDirectDownload(ids[0], [sec])
  close()
}

async function confirm() {
  const ids = store.exportTargetIds
  if (!ids.length || !sections.value.length) return
  downloading.value = true
  error.value = ''

  try {
    if (ids.length === 1) {
      triggerDirectDownload(ids[0], sections.value)
      close()
    } else {
      const blob = await ocrApi.exportBatchZip({
        document_ids: ids,
        format: format.value,
        layout: layout.value,
        sections: sections.value,
        include_language_tags: false,
        include_original_images: false,
      })
      const blobUrl = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = blobUrl
      a.download = `批量导出_${format.value}.zip`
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
  max-width: 680px;
  background: var(--c-panel);
  border-radius: 14px;
  border: 1px solid var(--c-border);
  box-shadow: 0 18px 48px rgba(0, 0, 0, 0.18);
  display: flex;
  flex-direction: column;
}

.modal-head {
  padding: 16px 20px;
  border-bottom: 1px solid var(--c-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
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

.sec-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.sec-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid var(--c-border-strong);
  background: var(--c-panel);
  cursor: pointer;
}
.sec-left {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.quick-dl {
  padding: 3px 9px;
  border-radius: 7px;
  border: 1px solid var(--c-accent-line);
  background: var(--c-panel);
  color: var(--c-accent);
  cursor: pointer;
  white-space: nowrap;
}
.quick-dl:hover {
  background: var(--c-accent);
  color: #fff;
}
.sec-card.on {
  border-color: var(--c-accent);
  background: var(--c-accent-soft);
  color: var(--c-accent);
  font-weight: 700;
}
.sec-card input {
  width: 18px;
  height: 18px;
}

.layout-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.choice-card {
  padding: 12px 14px;
  border: 1px solid var(--c-border-strong);
  border-radius: 10px;
  background: var(--c-panel);
  text-align: left;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.choice-card.on {
  border-color: var(--c-accent);
  background: var(--c-accent-soft);
}
.choice-title {
  font-weight: 700;
}
.choice-sub {
  color: var(--c-text-3);
}

.format-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.export-hint {
  padding: 10px 14px;
  border-radius: 10px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  color: var(--c-text-2);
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
}

@media (max-width: 600px) {
  .backdrop {
    padding: 10px;
  }
  .modal {
    max-height: 90dvh;
  }
  .modal-head,
  .modal-foot {
    padding: 12px 14px;
  }
  .modal-body {
    flex: 1;
    overflow-y: auto;
    padding: 14px;
    gap: 14px;
  }
  .layout-grid,
  .format-grid,
  .sec-grid {
    grid-template-columns: 1fr;
  }
}
</style>
