<template>
  <main v-if="!store.authReady" class="boot-wait">正在验证访问权限...</main>
  <LoginGate v-else-if="store.authRequired && !store.authenticated" />
  <div v-else class="shell">
    <AppHeader />

    <div v-if="store.errorMessage" class="toast">
      <span>{{ store.errorMessage }}</span>
      <button class="icon-btn" @click="store.errorMessage = ''">
        <Icon name="close" :size="18" />
      </button>
    </div>

    <div class="body">
      <SideNav />
      <HomeUploadView v-if="store.view === 'home'" />
      <LibraryView v-else-if="store.view === 'library'" />
      <SystemSettingsView v-else-if="store.view === 'settings'" />
      <WorkspaceView v-else />
    </div>

    <ParseConfigDrawer />
    <ExportModal />
    <GlobalRagWidget />
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted } from 'vue'
import AppHeader from '@/components/AppHeader.vue'
import LoginGate from '@/components/LoginGate.vue'
import SideNav from '@/components/SideNav.vue'
import HomeUploadView from '@/components/HomeUploadView.vue'
import LibraryView from '@/components/LibraryView.vue'
import SystemSettingsView from '@/components/SystemSettingsView.vue'
import WorkspaceView from '@/components/WorkspaceView.vue'
import ParseConfigDrawer from '@/components/ParseConfigDrawer.vue'
import ExportModal from '@/components/ExportModal.vue'
import GlobalRagWidget from '@/components/GlobalRagWidget.vue'
import Icon from '@/components/Icon.vue'
import { useOcrStore } from '@/stores/ocrStore'

const store = useOcrStore()

function onResize() {
  if (window.innerWidth < 1100 && store.view === 'workspace') {
    store.sidebarOpen = false
  }
}

function onPageHide() {
  if (store.authenticated && store.systemStatus?.auto_release_vram !== false && navigator.sendBeacon) {
    navigator.sendBeacon('/api/system/client-disconnect')
  }
}

onMounted(() => {
  store.init()
  window.addEventListener('resize', onResize)
  window.addEventListener('pagehide', onPageHide)
})

onUnmounted(() => {
  window.removeEventListener('resize', onResize)
  window.removeEventListener('pagehide', onPageHide)
})
</script>

<style scoped>
.shell {
  width: 100%;
  height: 100vh;
  height: 100dvh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: var(--c-bg);
}

.body {
  flex: 1;
  min-width: 0;
  min-height: 0;
  display: flex;
}

.toast {
  position: fixed;
  top: 68px;
  right: 20px;
  z-index: 90;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border-radius: 8px;
  background: var(--c-panel);
  border: 1px solid var(--c-danger);
  color: var(--c-danger);
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.12);
}

.boot-wait {
  min-height: 100vh;
  min-height: 100dvh;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-text-2);
  background: var(--c-bg);
}

@media (max-width: 640px) {
  .toast {
    top: calc(var(--header-h) + 8px);
    left: 12px;
    right: 12px;
    justify-content: space-between;
  }
}
</style>
