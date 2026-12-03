<template>
  <div class="app-shell">
    <TopHeader />

    <div v-if="store.errorBanner" class="error-strip panel">
      <span>{{ store.errorBanner }}</span>
      <button class="btn" @click="store.errorBanner = ''">关闭</button>
    </div>

    <UploadPanel />

    <main class="main-grid">
      <DocumentQueue />
      <ComparisonWorkspace />
    </main>

    <ExportModal />
  </div>
</template>

<script setup lang="ts">
import { onMounted } from 'vue'
import TopHeader from '@/components/TopHeader.vue'
import UploadPanel from '@/components/UploadPanel.vue'
import DocumentQueue from '@/components/DocumentQueue.vue'
import ComparisonWorkspace from '@/components/ComparisonWorkspace.vue'
import ExportModal from '@/components/ExportModal.vue'
import { useOcrStore } from '@/stores/ocrStore'

const store = useOcrStore()

onMounted(() => {
  store.init()
})
</script>

<style scoped>
.app-shell {
  min-height: 100vh;
  padding: 18px 22px 28px 22px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  max-width: 1920px;
  margin: 0 auto;
}

.error-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 18px;
  border-color: #f3b5b5;
  background: var(--accent-danger-soft);
  color: var(--accent-danger);
}

.main-grid {
  display: grid;
  grid-template-columns: 380px minmax(0, 1fr);
  gap: 16px;
  align-items: stretch;
  flex: 1;
}

@media (max-width: 1120px) {
  .main-grid {
    grid-template-columns: 1fr;
  }
}
</style>
