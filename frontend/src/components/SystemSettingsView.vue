<template>
  <main class="settings-view">
    <div class="settings-inner">
      <div class="section">
        <h2>默认模型与推理服务</h2>
        <div class="cards-grid">
          <div class="stat-card active">
            <div class="card-top">
              <span class="card-title">PaddleOCR-VL-1.8</span>
              <span class="tag-pill">BF16 全精度</span>
            </div>
            <div class="card-val">
              {{ store.systemStatus?.vllm_connected ? '推理服务在线' : '等待连接' }}
            </div>
          </div>

          <div class="stat-card">
            <div class="card-top">
              <span class="card-title">版面分析引擎</span>
            </div>
            <div class="card-val">PP-DocLayoutV4</div>
          </div>

          <div class="stat-card">
            <div class="card-top">
              <span class="card-title">多进程预处理</span>
            </div>
            <div class="card-val">{{ store.systemStatus?.preprocess_processes ?? 24 }} 进程</div>
          </div>

          <div class="stat-card">
            <div class="card-top">
              <span class="card-title">并发识别调度</span>
            </div>
            <div class="card-val">
              {{ store.systemStatus?.ocr_workers ?? 12 }} 线程 · {{ store.systemStatus?.vl_rec_max_concurrency ?? 64 }} 并发
            </div>
          </div>
        </div>
      </div>

      <div class="section">
        <h2>默认识别与阅读偏好</h2>
        <div class="pref-card">
          <div class="pref-row">
            <span>默认预处理模式</span>
            <select v-model="store.preprocessMode" class="select">
              <option value="auto">自动判定</option>
              <option value="photo">拍摄图矫正</option>
              <option value="scan">扫描件增强</option>
              <option value="electronic">电子版渲染</option>
              <option value="none">保留原图</option>
            </select>
          </div>

          <div class="pref-row">
            <span>识别结果字体风格</span>
            <select v-model="store.reader.fontPreset" class="select">
              <option value="sans">思源黑体 · PaddleOCR 默认</option>
              <option value="serif">思源宋体 · 典籍衬线</option>
              <option value="kai">楷体雅韵 · 传统阅读</option>
            </select>
          </div>

          <div class="pref-row">
            <span>识别结果默认字号</span>
            <select v-model.number="store.reader.fontSizePt" class="select">
              <option :value="14">14pt</option>
              <option :value="15">15pt</option>
              <option :value="16">16pt</option>
              <option :value="18">18pt</option>
              <option :value="20">20pt</option>
            </select>
          </div>
        </div>
      </div>
    </div>
  </main>
</template>

<script setup lang="ts">
import { useOcrStore } from '@/stores/ocrStore'

const store = useOcrStore()
</script>

<style scoped>
.settings-view {
  flex: 1;
  min-width: 0;
  min-height: 0;
  overflow-y: auto;
  background: var(--c-panel);
  padding: clamp(24px, 4vw, 48px);
}

.settings-inner {
  max-width: 1040px;
  display: flex;
  flex-direction: column;
  gap: 32px;
}

.section {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.cards-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 14px;
}

.stat-card {
  padding: 16px;
  border-radius: 10px;
  border: 1px solid var(--c-border);
  background: var(--c-panel);
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.stat-card.active {
  border-color: var(--c-accent);
  box-shadow: 0 2px 10px rgba(59, 91, 219, 0.08);
}

.card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.card-title {
  font-weight: 700;
}
.tag-pill {
  padding: 2px 8px;
  border-radius: 4px;
  background: var(--c-accent-soft);
  color: var(--c-accent);
  font-weight: 600;
}
.card-val {
  color: var(--c-text-2);
}

.pref-card {
  padding: 18px 20px;
  border-radius: 10px;
  border: 1px solid var(--c-border);
  background: var(--c-bg);
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.pref-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}
.pref-row .select {
  min-width: 240px;
}
</style>
