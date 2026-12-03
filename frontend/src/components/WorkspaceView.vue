<template>
  <div class="workspace">
    <!-- Narrow viewport toggle -->
    <div class="mobile-switch">
      <div class="seg">
        <button :class="{ on: store.mobilePane === 'source' }" @click="store.mobilePane = 'source'">
          原文对照
        </button>
        <button :class="{ on: store.mobilePane === 'result' }" @click="store.mobilePane = 'result'">
          识别结果
        </button>
      </div>
    </div>

    <div class="split" :class="`mobile-${store.mobilePane}`">
      <SourcePane class="pane-left" />
      <ResultPane class="pane-right" />
    </div>
  </div>
</template>

<script setup lang="ts">
import SourcePane from './SourcePane.vue'
import ResultPane from './ResultPane.vue'
import { useOcrStore } from '@/stores/ocrStore'

const store = useOcrStore()
</script>

<style scoped>
.workspace {
  flex: 1;
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.mobile-switch {
  display: none;
  padding: 8px 14px;
  background: var(--c-panel);
  border-bottom: 1px solid var(--c-border);
}

.split {
  flex: 1;
  min-width: 0;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
}

@media (max-width: 960px) {
  .mobile-switch {
    display: flex;
    justify-content: center;
  }
  .split {
    grid-template-columns: minmax(0, 1fr);
  }
  .split.mobile-source .pane-right {
    display: none;
  }
  .split.mobile-result .pane-left {
    display: none;
  }
}
</style>
