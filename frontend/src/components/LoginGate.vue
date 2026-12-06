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
          <p class="sub">多语种文献智能解析与个人图书馆平台</p>
        </div>
      </div>

      <div class="mode-tabs">
        <button
          type="button"
          class="tab-btn"
          :class="{ active: mode === 'login' }"
          @click="switchMode('login')"
        >
          账号登录
        </button>
        <button
          type="button"
          class="tab-btn"
          :class="{ active: mode === 'register' }"
          @click="switchMode('register')"
        >
          注册个人图书馆
        </button>
      </div>

      <label class="field">
        <span>用户名</span>
        <input
          v-model="username"
          type="text"
          class="input f-input"
          :placeholder="mode === 'register' ? '3~32 位字母/数字/下划线...' : '请输入您的用户名...'"
          autocomplete="username"
          autofocus
        />
      </label>

      <label v-if="mode === 'register'" class="field">
        <span>显示名称（选填）</span>
        <input
          v-model="displayName"
          type="text"
          class="input f-input"
          placeholder="例如：张研究员"
        />
      </label>

      <label class="field">
        <span>{{ mode === 'register' ? '设置密码（至少 6 位）' : '登录密码' }}</span>
        <div class="pw-row">
          <input
            v-model="password"
            :type="showPw ? 'text' : 'password'"
            class="input pw-input"
            placeholder="请输入密码..."
            :autocomplete="mode === 'register' ? 'new-password' : 'current-password'"
          />
          <button type="button" class="btn" @click="showPw = !showPw">
            {{ showPw ? '隐藏' : '显示' }}
          </button>
        </div>
      </label>

      <label v-if="mode === 'register'" class="field">
        <span>确认密码</span>
        <input
          v-model="confirmPassword"
          :type="showPw ? 'text' : 'password'"
          class="input f-input"
          placeholder="请再次输入密码..."
          autocomplete="new-password"
        />
      </label>

      <div v-if="localErr || store.authError" class="err-box">{{ localErr || store.authError }}</div>

      <button type="submit" class="btn btn-primary btn-block login-btn" :disabled="store.authLoading || !canSubmit">
        {{
          store.authLoading
            ? mode === 'register'
              ? '正在创建账号...'
              : '正在安全验证...'
            : mode === 'register'
              ? '注册并进入个人图书馆'
              : '登录进入工作台'
        }}
      </button>

      <div class="login-tip">
        仅限已注册账号访问工作台 · 每位用户的文档、问答与知识图谱严格隔离存储
      </div>
    </form>
  </main>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useOcrStore } from '@/stores/ocrStore'

const store = useOcrStore()
const mode = ref<'login' | 'register'>('login')
const username = ref('')
const displayName = ref('')
const password = ref('')
const confirmPassword = ref('')
const showPw = ref(false)
const localErr = ref('')

const canSubmit = computed(() => {
  if (!username.value.trim() || !password.value) return false
  if (mode.value === 'register' && password.value !== confirmPassword.value) return false
  return true
})

function switchMode(next: 'login' | 'register') {
  mode.value = next
  localErr.value = ''
  store.authError = ''
}

async function submit() {
  localErr.value = ''
  const uname = username.value.trim()
  if (!uname || !password.value) return
  if (mode.value === 'register') {
    if (!/^[a-zA-Z0-9_.-]{3,32}$/.test(uname)) {
      localErr.value = '用户名需为 3~32 位字母、数字、下划线、点或连字符'
      return
    }
    if (password.value.length < 6) {
      localErr.value = '密码长度不能少于 6 位'
      return
    }
    if (password.value !== confirmPassword.value) {
      localErr.value = '两次输入的密码不一致'
      return
    }
    const ok = await store.register(uname, password.value, displayName.value.trim())
    if (ok) {
      password.value = ''
      confirmPassword.value = ''
    }
    return
  }
  const ok = await store.login(uname, password.value)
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
  padding: 26px 26px 22px;
  box-shadow: 0 20px 48px rgba(15, 23, 42, 0.1);
  display: flex;
  flex-direction: column;
  gap: 15px;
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
  font-size: 13px;
  color: var(--c-text-2);
}

.mode-tabs {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
  padding: 4px;
  border-radius: 10px;
  background: #f1f5f9;
}

.tab-btn {
  height: 36px;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: var(--c-text-2);
  font-weight: 600;
  font-size: 13.5px;
  cursor: pointer;
  transition: background 0.15s, color 0.15s;
}

.tab-btn.active {
  background: #fff;
  color: var(--c-accent);
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.08);
}

.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  color: var(--c-text);
  font-weight: 600;
  font-size: 13.5px;
}

.f-input,
.pw-input {
  height: 42px;
}

.pw-row {
  display: flex;
  gap: 8px;
}
.pw-input {
  flex: 1;
  min-width: 0;
}

.err-box {
  padding: 10px 12px;
  border-radius: 8px;
  background: #fee2e2;
  color: #b91c1c;
  font-size: 13px;
}

.login-btn {
  height: 44px;
  font-weight: 700;
}

.login-tip {
  font-size: 12px;
  color: var(--c-text-3);
  text-align: center;
  line-height: 1.5;
}
</style>
