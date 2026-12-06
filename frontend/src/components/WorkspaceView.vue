<template>
  <div class="workspace">
    <!-- Narrow viewport toggle -->
    <div class="mobile-switch">
      <div class="seg">
        <button :class="{ on: store.mobilePane === 'source' }" @click="store.mobilePane = 'source'">
          原文对照
        </button>
        <button :class="{ on: store.mobilePane === 'result' }" @click="store.mobilePane = 'result'">
          {{ isThreeCol ? '识别原文' : '解析与翻译' }}
        </button>
        <button
          v-if="isThreeCol"
          :class="{ on: store.mobilePane === 'translate' }"
          @click="store.mobilePane = 'translate'"
        >
          中文译文
        </button>
      </div>
    </div>

    <!-- 3-column layout when 翻译 tab is active: 左原文 PDF / 中 OCR 文本 / 右中文译文 -->
    <div
      class="split"
      :class="[`mobile-${store.mobilePane}`, { 'three-col': isThreeCol }]"
    >
      <SourcePane class="pane-left" />
      <ResultPane class="pane-center" />
      <TranslatePane v-if="isThreeCol" class="pane-right" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, watch } from 'vue'
import SourcePane from './SourcePane.vue'
import ResultPane from './ResultPane.vue'
import TranslatePane from './TranslatePane.vue'
import { useOcrStore } from '@/stores/ocrStore'

const store = useOcrStore()
const isThreeCol = computed(() => store.resultTab === 'translate')

watch(isThreeCol, (active) => {
  if (!active && store.mobilePane === 'translate') {
    store.mobilePane = 'result'
  }
})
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

.split.three-col {
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1fr);
}

@media (max-width: 1120px) {
  .split.three-col {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  }
  .split.three-col .pane-left {
    display: none;
  }
}

@media (max-width: 960px) {
  .mobile-switch {
    display: flex;
    justify-content: center;
    padding: 6px 10px;
  }
  .split,
  .split.three-col {
    grid-template-columns: minmax(0, 1fr);
  }
  .split.mobile-source .pane-center,
  .split.mobile-source .pane-right {
    display: none;
  }
  .split.mobile-result .pane-left,
  .split.mobile-result .pane-right,
  .split.three-col.mobile-result .pane-left,
  .split.three-col.mobile-result .pane-right {
    display: none;
  }
  .split.mobile-translate .pane-left,
  .split.mobile-translate .pane-center {
    display: none;
  }
}
</style>
