<template>
  <header class="top-header panel">
    <div class="brand-group">
      <div class="brand-seal">识</div>
      <h1>多语种文档识别平台</h1>
    </div>

    <div class="status-group">
      <span class="badge badge-indigo">
        模型：{{ store.systemStatus?.model_name || 'PaddleOCR-VL-1.8-0.9B' }}
      </span>
      <span
        class="badge"
        :class="store.systemStatus?.vllm_connected ? 'badge-jade' : 'badge-amber'"
      >
        {{ store.systemStatus?.vllm_connected ? '推理服务在线' : '推理服务连接中' }}
      </span>
      <span class="badge">
        进程 {{ store.systemStatus?.preprocess_processes ?? 4 }} · 线程 {{ store.systemStatus?.ocr_workers ?? 4 }}
      </span>
      <span v-if="store.overallStats.processing > 0" class="badge badge-seal">
        处理中 {{ store.overallStats.processing }} 份 · {{ store.overallStats.progress }}%
      </span>
    </div>
  </header>
</template>

<script setup lang="ts">
import { useOcrStore } from '@/stores/ocrStore'

const store = useOcrStore()
</script>

<style scoped>
.top-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 16px 24px;
  border-radius: var(--radius-md);
  flex-wrap: wrap;
}

.brand-group {
  display: flex;
  align-items: center;
  gap: 14px;
}

.brand-seal {
  width: 44px;
  height: 44px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--accent-seal);
  color: #ffffff;
  font-size: 18pt;
  font-weight: 700;
  border-radius: var(--radius-sm);
  border: 2px solid #7c2d12;
  flex-shrink: 0;
}

.status-group {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
</style>
