<template>
  <main class="login-gate">
    <form class="login-card" @submit.prevent="submit">
      <div class="login-brand">
        <svg class="brand-svg" width="44" height="44" viewBox="0 0 36 36" fill="none" aria-hidden="true">
          <defs>
            <linearGradient id="wlLoginGrad" x1="2" y1="2" x2="34" y2="34" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stop-color="#1e40af" />
              <stop offset="55%" stop-color="#3151d8" />
              <stop offset="100%" stop-color="#5b6df2" />
            </linearGradient>
          </defs>
          <rect x="2" y="2" width="32" height="32" rx="9" fill="url(#wlLoginGrad)" />
          <path d="M10 11.5C10 10.67 10.67 10 11.5 10H18V26H11.5C10.67 26 10 25.33 10 24.5V11.5Z" fill="rgba(255,255,255,0.92)" />
          <path d="M19.5 10H24.5C25.33 10 26 10.67 26 11.5V19L20.5 26H19.5V10Z" fill="rgba(255,255,255,0.68)" />
          <circle cx="24" cy="23.5" r="2.5" fill="#93c5fd" />
        </svg>
        <div>
          <h1>文澜智析</h1>
          <p class="sub">多语种文献智能解析平台 · 访问验证</p>
        </div>
      </div>

      <label class="field">
        <span>访问密码</span>
        <div class="pw-row">
          <input
            v-model="password"
            :type="showPw ? 'text' : 'password'"
            class="input pw-input"
            placeholder="请输入访问密码..."
            autocomplete="current-password"
            autofocus
          />
          <button type="button" class="btn" @click="showPw = !showPw">
            {{ showPw ? '隐藏' : '显示' }}
          </button>
        </div>
      </label>

      <div v-if="store.authError" class="err-box">{{ store.authError }}</div>

      <button type="submit" class="btn btn-primary btn-block login-btn" :disabled="store.authLoading || !password.trim()">
        {{ store.authLoading ? '正在验证...' : '进入工作台' }}
      </button>

      <div class="login-tip">登录后可在右上角「模型与显存设置」中随时修改密码与域名隧道</div>
    </form>
  </main>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useOcrStore } from '@/stores/ocrStore'

const store = useOcrStore()
const password = ref('')
const showPw = ref(false)

async function submit() {
  if (!password.value.trim()) return
  const ok = await store.login(password.value)
  if (ok) password.value = ''
}
</script>

<style scoped>
.login-gate {
  min-height: 100vh;
  min-height: 100dvh;
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  background:
    radial-gradient(60% 55% at 18% 22%, rgba(52, 86, 209, 0.14) 0%, rgba(52, 86, 209, 0) 70%),
    radial-gradient(50% 55% at 86% 24%, rgba(56, 139, 253, 0.13) 0%, rgba(56, 139, 253, 0) 72%),
    linear-gradient(180deg, #f3f7ff 0%, #f5f6f8 65%, #f5f6f8 100%);
}

.login-card {
  width: min(460px, 100%);
  background: #fff;
  border: 1px solid var(--c-border);
  border-radius: 16px;
  padding: 28px 28px 24px;
  box-shadow: 0 20px 48px rgba(15, 23, 42, 0.1);
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.login-brand {
  display: flex;
  align-items: center;
  gap: 14px;
}

.brand-svg {
  border-radius: 11px;
  box-shadow: 0 4px 12px rgba(49, 81, 216, 0.25);
  flex-shrink: 0;
}

.login-brand h1 {
  margin: 0;
  font-size: 20pt;
  color: var(--c-text);
}

.sub {
  margin: 2px 0 0;
  color: var(--c-text-2);
}

.field {
  display: flex;
  flex-direction: column;
  gap: 8px;
  color: var(--c-text);
  font-weight: 600;
}

.pw-row {
  display: flex;
  gap: 8px;
}
.pw-input {
  flex: 1;
  min-width: 0;
  height: 44px;
}

.err-box {
  padding: 10px 12px;
  border-radius: 8px;
  background: #fee2e2;
  color: #b91c1c;
}

.login-btn {
  height: 46px;
  font-weight: 700;
}

.login-tip {
  color: var(--c-text-3);
  text-align: center;
}
</style>
