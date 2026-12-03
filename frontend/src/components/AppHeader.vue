<template>
  <header class="app-header">
    <div class="left">
      <button class="icon-btn" title="侧栏" @click="store.sidebarOpen = !store.sidebarOpen">
        <Icon name="menu" />
      </button>
      <button class="brand" @click="store.goHome()">
        <span class="brand-mark">识</span>
        <span class="brand-name">多语种文档解析</span>
      </button>
    </div>

    <div class="right">
      <span v-if="store.activeProcessing > 0" class="chip">
        解析中 {{ store.activeProcessing }}
      </span>
      <span class="chip model-chip">
        <i class="dot" :class="{ ok: store.systemStatus?.vllm_connected }" />
        PaddleOCR-VL-1.8
      </span>
    </div>
  </header>
</template>

<script setup lang="ts">
import Icon from './Icon.vue'
import { useOcrStore } from '@/stores/ocrStore'

const store = useOcrStore()
</script>

<style scoped>
.app-header {
  height: var(--header-h);
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 16px 0 10px;
  background: var(--c-panel);
  border-bottom: 1px solid var(--c-border);
}

.left,
.right {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  border: none;
  background: transparent;
  cursor: pointer;
  padding: 0;
  min-width: 0;
}

.brand-mark {
  width: 30px;
  height: 30px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 6px;
  background: var(--c-accent);
  color: #fff;
  font-weight: 700;
  flex-shrink: 0;
}

.brand-name {
  font-size: var(--fs-h2);
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--c-border-strong);
}
.dot.ok {
  background: #2f9e44;
}

@media (max-width: 640px) {
  .model-chip {
    display: none;
  }
}
</style>
