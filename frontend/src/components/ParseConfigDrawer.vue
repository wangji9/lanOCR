<template>
  <div v-if="store.configDrawerOpen" class="drawer-backdrop" @click.self="store.configDrawerOpen = false">
    <aside class="drawer">
      <div class="drawer-head">
        <h2>PaddleOCR-VL-1.8 解析与排版设置</h2>
        <button class="icon-btn" @click="store.configDrawerOpen = false">
          <Icon name="close" :size="20" />
        </button>
      </div>

      <div class="drawer-tabs">
        <button :class="{ on: tab === 'typo' }" @click="tab = 'typo'">排版与显示</button>
        <button :class="{ on: tab === 'parse' }" @click="tab = 'parse'">预处理与重识</button>
      </div>

      <div v-if="tab === 'typo'" class="drawer-body">
        <div class="section-title">识别正文样式</div>

        <div class="field-row">
          <span>字体风格</span>
          <select v-model="store.reader.fontPreset" class="select">
            <option value="serif">宋体（思源宋体）</option>
            <option value="sans">黑体（思源黑体）</option>
            <option value="kai">楷体雅韵</option>
          </select>
        </div>

        <div class="field-row">
          <span>正文字号</span>
          <select v-model.number="store.reader.fontSizePt" class="select">
            <option :value="14">14pt</option>
            <option :value="15">15pt</option>
            <option :value="16">16pt</option>
            <option :value="18">18pt</option>
            <option :value="20">20pt</option>
            <option :value="22">22pt</option>
          </select>
        </div>

        <div class="field-row">
          <span>段落行距</span>
          <select v-model.number="store.reader.lineHeight" class="select">
            <option :value="1.6">1.6</option>
            <option :value="1.8">1.8</option>
            <option :value="2.0">2.0</option>
          </select>
        </div>

        <div class="field-row">
          <span>阅读背景</span>
          <select v-model="store.reader.paperTheme" class="select">
            <option value="white">纯白画纸</option>
            <option value="ivory">温润宣纸</option>
            <option value="slate">柔和浅灰</option>
          </select>
        </div>

        <div class="switch-row">
          <span>显示区块语种标注</span>
          <label class="switch">
            <input v-model="store.reader.showLanguageTags" type="checkbox" />
            <span class="slider" />
          </label>
        </div>

        <div class="switch-row">
          <span>解析结果下方显示中文译文</span>
          <label class="switch">
            <input v-model="store.reader.showInlineTranslation" type="checkbox" />
            <span class="slider" />
          </label>
        </div>
      </div>

      <div v-else class="drawer-body">
        <div class="section-title">图像预处理策略</div>

        <div class="mode-list">
          <button
            v-for="opt in modes"
            :key="opt.value"
            type="button"
            class="mode-item"
            :class="{ on: selectedMode === opt.value }"
            @click="selectedMode = opt.value"
          >
            {{ opt.label }}
          </button>
        </div>

        <div class="section-title">模型运行参数</div>
        <div class="param-card">
          <div class="param-line"><span>解析模型</span><span>PaddleOCR-VL-1.8 (BF16)</span></div>
          <div class="param-line"><span>版面引擎</span><span>PP-DocLayoutV4</span></div>
          <div class="param-line"><span>渲染分辨率</span><span>240 DPI</span></div>
          <div class="param-line">
            <span>并发能力</span>
            <span>{{ store.systemStatus?.preprocess_processes ?? 24 }} 进程 / {{ store.systemStatus?.ocr_workers ?? 12 }} 线程</span>
          </div>
        </div>
      </div>

      <div class="drawer-foot">
        <button class="btn" @click="resetSettings">恢复默认</button>
        <button
          v-if="tab === 'parse' && store.activeDocument"
          class="btn btn-primary"
          :disabled="store.activeDocument.status === 'processing'"
          @click="applyAndReprocess"
        >
          应用并重新解析
        </button>
        <button v-else class="btn btn-primary" @click="store.configDrawerOpen = false">
          完成
        </button>
      </div>
    </aside>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import Icon from './Icon.vue'
import { ocrApi } from '@/api/client'
import { useOcrStore } from '@/stores/ocrStore'
import type { PreprocessMode } from '@/types/ocr'

const store = useOcrStore()
const tab = ref<'typo' | 'parse'>('typo')
const selectedMode = ref<PreprocessMode>('auto')

const modes: Array<{ value: PreprocessMode; label: string }> = [
  { value: 'auto', label: '自动判定（拍摄 / 扫描 / 电子版）' },
  { value: 'photo', label: '拍摄图增强（透视矫正 + 阴影均衡）' },
  { value: 'scan', label: '扫描件增强（角度纠偏 + 去噪锐化）' },
  { value: 'electronic', label: '电子版高保真渲染' },
  { value: 'none', label: '保留原图不处理' },
]

watch(
  () => store.activeDocument?.preprocess_mode,
  (m) => {
    if (m === 'auto' || m === 'photo' || m === 'scan' || m === 'electronic' || m === 'none') {
      selectedMode.value = m
    }
  },
  { immediate: true }
)

function resetSettings() {
  store.reader.fontPreset = 'serif'
  store.reader.fontSizePt = 15
  store.reader.lineHeight = 1.8
  store.reader.paperTheme = 'white'
  store.reader.showLanguageTags = false
  store.reader.showInlineTranslation = true
  selectedMode.value = 'auto'
}

async function applyAndReprocess() {
  const doc = store.activeDocument
  if (!doc) return
  await ocrApi.updateDocumentMeta(doc.id, { preprocess_mode: selectedMode.value })
  await store.reprocess(doc.id)
  store.configDrawerOpen = false
}
</script>

<style scoped>
.drawer-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.25);
  display: flex;
  justify-content: flex-end;
  z-index: 90;
}

.drawer {
  width: min(440px, 100vw);
  height: 100%;
  background: var(--c-panel);
  border-left: 1px solid var(--c-border);
  box-shadow: -8px 0 32px rgba(0, 0, 0, 0.12);
  display: flex;
  flex-direction: column;
}

.drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  border-bottom: 1px solid var(--c-border);
}

.drawer-tabs {
  display: flex;
  gap: 8px;
  padding: 12px 20px 0;
  border-bottom: 1px solid var(--c-border);
}
.drawer-tabs button {
  padding: 8px 14px;
  border: none;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--c-text-2);
  cursor: pointer;
}
.drawer-tabs button.on {
  color: var(--c-accent);
  border-bottom-color: var(--c-accent);
  font-weight: 600;
}

.drawer-body {
  flex: 1;
  overflow-y: auto;
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.section-title {
  font-weight: 700;
  color: var(--c-text);
  padding-bottom: 6px;
  border-bottom: 1px solid var(--c-border);
}

.field-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.field-row .select {
  min-width: 210px;
}

.switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 0;
}

.switch {
  position: relative;
  display: inline-block;
  width: 46px;
  height: 26px;
}
.switch input {
  opacity: 0;
  width: 0;
  height: 0;
}
.slider {
  position: absolute;
  inset: 0;
  border-radius: 999px;
  background: var(--c-border-strong);
  cursor: pointer;
  transition: background-color 0.2s;
}
.slider::before {
  content: '';
  position: absolute;
  width: 20px;
  height: 20px;
  left: 3px;
  top: 3px;
  border-radius: 50%;
  background: #fff;
  transition: transform 0.2s;
}
.switch input:checked + .slider {
  background: var(--c-accent);
}
.switch input:checked + .slider::before {
  transform: translateX(20px);
}

.mode-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.mode-item {
  padding: 10px 14px;
  border: 1px solid var(--c-border-strong);
  border-radius: var(--radius);
  background: var(--c-panel);
  text-align: left;
  cursor: pointer;
}
.mode-item.on {
  border-color: var(--c-accent);
  background: var(--c-accent-soft);
  color: var(--c-accent);
  font-weight: 600;
}

.param-card {
  padding: 12px 14px;
  border-radius: var(--radius);
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.param-line {
  display: flex;
  justify-content: space-between;
  gap: 10px;
}

.drawer-foot {
  padding: 14px 20px;
  border-top: 1px solid var(--c-border);
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  background: var(--c-bg);
}

@media (max-width: 480px) {
  .drawer-head,
  .drawer-body,
  .drawer-foot {
    padding-left: 14px;
    padding-right: 14px;
  }
  .drawer-tabs {
    padding: 10px 14px 0;
  }
  .field-row .select {
    min-width: 0;
    width: 100%;
  }
}
</style>
