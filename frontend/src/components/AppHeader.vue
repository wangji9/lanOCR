<template>
  <header class="app-header">
    <div class="left">
      <button class="icon-btn" title="切换侧栏" @click="store.sidebarOpen = !store.sidebarOpen">
        <Icon name="menu" />
      </button>
      <button class="brand" @click="store.goHome()">
        <svg class="brand-svg" width="34" height="34" viewBox="0 0 36 36" fill="none" aria-hidden="true">
          <defs>
            <linearGradient id="wlBrandGrad" x1="2" y1="2" x2="34" y2="34" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stop-color="#1e40af" />
              <stop offset="55%" stop-color="#3151d8" />
              <stop offset="100%" stop-color="#5b6df2" />
            </linearGradient>
          </defs>
          <rect x="2" y="2" width="32" height="32" rx="9" fill="url(#wlBrandGrad)" />
          <path d="M10 11.5C10 10.67 10.67 10 11.5 10H18V26H11.5C10.67 26 10 25.33 10 24.5V11.5Z" fill="rgba(255,255,255,0.92)" />
          <path d="M19.5 10H24.5C25.33 10 26 10.67 26 11.5V19L20.5 26H19.5V10Z" fill="rgba(255,255,255,0.68)" />
          <circle cx="24" cy="23.5" r="2.5" fill="#93c5fd" />
        </svg>
        <span class="brand-name">文澜智析</span>
      </button>
    </div>

    <div class="right">
      <span v-if="store.activeProcessing > 0" class="proc-badge">
        <i class="pulse-dot" />
        正在处理 {{ store.activeProcessing }} 份
      </span>

      <button
        v-if="store.activeProcessing > 0"
        type="button"
        class="btn header-ctrl-btn"
        title="安全暂停队列中的任务，保留已完成页面供下次断点续跑"
        @click="store.pauseAllTasks()"
      >
        暂停任务
      </button>

      <button
        v-if="store.resumableCount > 0"
        type="button"
        class="btn header-resume-btn"
        title="从断点处继续未完成的识别或翻译任务"
        @click="store.resumeAllTasks()"
      >
        断点续跑（{{ store.resumableCount }}）
      </button>

      <button
        v-if="store.isAdmin"
        class="btn header-api-btn"
        title="切换或配置 AI 模型 API"
        @click="store.openSettings()"
      >
        <Icon name="plug" :size="17" />
        <span>{{ activeApiText }}</span>
      </button>

      <button
        class="btn btn-primary header-rag-btn"
        @click="store.openGlobalRag()"
      >
        <Icon name="sparkles" :size="17" />
        <span class="rag-lbl-full">全局智能问答</span>
        <span class="rag-lbl-short">问答</span>
      </button>

      <span v-if="store.currentUser" class="user-pill" :title="`当前登录账号：${store.currentUser.username}`">
        <span class="user-name">{{ store.currentUser.display_name || store.currentUser.username }}</span>
        <span v-if="store.isAdmin" class="role-badge">管理员</span>
      </span>

      <button
        v-if="store.authenticated"
        type="button"
        class="btn header-ctrl-btn"
        title="修改当前账号登录密码"
        @click="openPwModal"
      >
        改密
      </button>

      <button
        v-if="store.authRequired && store.authenticated"
        type="button"
        class="btn header-ctrl-btn"
        title="退出登录并锁定工作台"
        @click="store.logout()"
      >
        退出
      </button>
    </div>
  </header>

  <!-- Self-Service Change Password Modal (All Logged-in Users) -->
  <div v-if="pwModalOpen" class="pw-modal-mask" @click="pwModalOpen = false">
    <form class="pw-modal-card" @click.stop @submit.prevent="submitPwChange">
      <h3>修改登录密码（{{ store.currentUser?.username }}）</h3>
      <input v-model="curPw" type="password" class="input" placeholder="当前登录密码" autocomplete="current-password" />
      <input v-model="newPw" type="password" class="input" placeholder="新密码（至少 6 位）" autocomplete="new-password" />
      <input v-model="confirmPw" type="password" class="input" placeholder="确认新密码" autocomplete="new-password" />
      <div v-if="pwErr" class="pw-err">{{ pwErr }}</div>
      <div v-if="pwOk" class="pw-ok">{{ pwOk }}</div>
      <div class="pw-acts">
        <button type="button" class="btn" @click="pwModalOpen = false">取消</button>
        <button type="submit" class="btn btn-primary" :disabled="pwSaving">
          {{ pwSaving ? '保存中...' : '确认修改' }}
        </button>
      </div>
    </form>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import { ocrApi } from '@/api/client'
import { useOcrStore } from '@/stores/ocrStore'

const store = useOcrStore()
const pwModalOpen = ref(false)
const curPw = ref('')
const newPw = ref('')
const confirmPw = ref('')
const pwSaving = ref(false)
const pwErr = ref('')
const pwOk = ref('')

function openPwModal() {
  curPw.value = ''
  newPw.value = ''
  confirmPw.value = ''
  pwErr.value = ''
  pwOk.value = ''
  pwModalOpen.value = true
}

async function submitPwChange() {
  pwErr.value = ''
  pwOk.value = ''
  if (!curPw.value || newPw.value.length < 6) {
    pwErr.value = '请输入当前密码且新密码不少于 6 位'
    return
  }
  if (newPw.value !== confirmPw.value) {
    pwErr.value = '两次输入的新密码不一致'
    return
  }
  pwSaving.value = true
  try {
    await ocrApi.changePassword(curPw.value, newPw.value)
    pwOk.value = '密码已修改成功'
    window.setTimeout(() => {
      pwModalOpen.value = false
    }, 1000)
  } catch (err: any) {
    pwErr.value = err?.message || '修改密码失败'
  } finally {
    pwSaving.value = false
  }
}

const activeApiText = computed(() => {
  const lbl = store.systemStatus?.active_ai_label || ''
  if (!lbl || store.systemStatus?.active_ai_profile_id === 'local') {
    return '本地 AI 引擎'
  }
  return lbl.split('·')[0].trim()
})
</script>

<style scoped>
.app-header {
  height: var(--header-h);
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 18px 0 10px;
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
  padding: 2px 4px;
  min-width: 0;
}

.brand-svg {
  flex-shrink: 0;
  box-shadow: 0 4px 10px rgba(49, 81, 216, 0.24);
  border-radius: 9px;
}

.brand-name {
  font-size: 17pt;
  font-weight: 700;
  letter-spacing: 0.04em;
  background: linear-gradient(90deg, #162d6b 0%, #3151d8 70%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  white-space: nowrap;
}

.proc-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 4px 12px;
  border-radius: 999px;
  background: var(--c-accent-soft);
  color: var(--c-accent);
  font-weight: 600;
}

.pulse-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--c-accent);
  animation: pulseDot 1.2s ease-in-out infinite;
}

@keyframes pulseDot {
  0%, 100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: 0.45;
    transform: scale(0.8);
  }
}

.header-ctrl-btn,
.header-resume-btn,
.header-api-btn {
  height: 38px;
  padding: 0 14px;
  border-color: var(--c-border-strong);
  font-weight: 600;
}
.header-resume-btn {
  background: #eff6ff;
  border-color: var(--c-accent-line);
  color: var(--c-accent);
}

.header-rag-btn {
  height: 38px;
  padding: 0 16px;
  font-weight: 600;
}
.user-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  font-size: 12.5px;
  color: var(--c-text);
  max-width: 150px;
}
.user-name {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  font-weight: 600;
}
.role-badge {
  font-size: 10.5px;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--c-accent-soft);
  color: var(--c-accent);
  flex-shrink: 0;
}
.pw-modal-mask {
  position: fixed;
  inset: 0;
  z-index: 160;
  background: rgba(15, 23, 42, 0.52);
  display: grid;
  place-items: center;
  padding: 16px;
}
.pw-modal-card {
  width: min(390px, 100%);
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  border-radius: 14px;
  padding: 20px;
  box-shadow: 0 20px 44px rgba(15, 23, 42, 0.25);
  display: flex;
  flex-direction: column;
  gap: 11px;
}
.pw-modal-card h3 {
  margin: 0 0 4px;
  font-size: 15px;
}
.pw-err { color: #b91c1c; font-size: 12.5px; }
.pw-ok { color: #047857; font-size: 12.5px; }
.pw-acts { display: flex; justify-content: flex-end; gap: 8px; margin-top: 4px; }
.rag-lbl-short {
  display: none;
}

@media (max-width: 720px) {
  .app-header {
    padding: 0 8px 0 6px;
    gap: 6px;
  }
  .left {
    gap: 6px;
    flex-shrink: 0;
  }
  .right {
    gap: 5px;
    flex: 1 1 0;
    min-width: 0;
    justify-content: flex-end;
    overflow-x: auto;
    scrollbar-width: none;
  }
  .right::-webkit-scrollbar {
    display: none;
  }
  .brand-svg {
    width: 28px;
    height: 28px;
  }
  .brand-name {
    font-size: 15.5px;
    letter-spacing: 0.02em;
  }
  .header-api-btn,
  .proc-badge,
  .user-pill {
    display: none;
  }
  .header-ctrl-btn,
  .header-resume-btn,
  .header-rag-btn {
    height: 30px;
    padding: 0 9px;
    font-size: 12.5px;
    flex-shrink: 0;
  }
}

@media (max-width: 520px) {
  .rag-lbl-full {
    display: none;
  }
  .rag-lbl-short {
    display: inline;
  }
}
</style>
