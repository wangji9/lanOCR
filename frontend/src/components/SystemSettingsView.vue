<template>
  <main class="settings-view">
    <div class="settings-inner">
      <!-- ccswitch-style External AI API Switcher -->
      <section class="section">
        <div class="sec-head">
          <h2>AI 模型切换中心（翻译 · 摘要 · RAG 问答）</h2>
          <button class="btn btn-primary" @click="openNewProfile">
            <Icon name="plus" :size="17" />
            新增外部 API 配置
          </button>
        </div>

        <div class="profiles-grid">
          <!-- Built-in Local Engine Card -->
          <div
            class="prof-card"
            :class="{ active: activeId === 'local' }"
          >
            <div class="prof-top">
              <div>
                <div class="prof-name">服务器本地多语种引擎</div>
                <div class="prof-sub">
                  翻译：{{ store.systemStatus?.translate_model || 'hy-mt1.5:7b' }} · 问答/摘要：{{ store.systemStatus?.llm_model || 'qwen3:4b' }}
                </div>
              </div>
              <span v-if="activeId === 'local'" class="active-badge">当前启用</span>
            </div>
            <div class="prof-actions">
              <button
                class="btn"
                :class="{ 'btn-primary': activeId !== 'local' }"
                :disabled="activeId === 'local'"
                @click="switchProfile('local')"
              >
                {{ activeId === 'local' ? '使用中' : '切换为本地模型' }}
              </button>
              <button class="btn" :disabled="testingId === 'local'" @click="runSavedTest('local')">
                {{ testingId === 'local' ? '检测中...' : '连通性检测' }}
              </button>
            </div>
          </div>

          <!-- User-added External API Profiles -->
          <div
            v-for="prof in store.aiProfiles"
            :key="prof.id"
            class="prof-card"
            :class="{ active: prof.is_active }"
          >
            <div class="prof-top">
              <div class="min-w0">
                <div class="prof-name">{{ prof.name }}</div>
                <div class="prof-sub">{{ prof.model_name }} · {{ prof.base_url }}</div>
                <div v-if="prof.last_status !== 'unknown'" class="prof-diag" :class="prof.last_status">
                  {{ prof.last_status === 'ok' ? `上次检测正常 (${prof.last_latency_ms} ms)` : prof.last_error }}
                </div>
              </div>
              <span v-if="prof.is_active" class="active-badge">当前启用</span>
            </div>

            <div class="prof-actions">
              <button
                class="btn"
                :class="{ 'btn-primary': !prof.is_active }"
                :disabled="prof.is_active"
                @click="switchProfile(prof.id)"
              >
                {{ prof.is_active ? '使用中' : '切换启用' }}
              </button>
              <button class="btn" :disabled="testingId === prof.id" @click="runSavedTest(prof.id)">
                {{ testingId === prof.id ? '检测中...' : '连通检测' }}
              </button>
              <button class="btn" @click="editProfile(prof)">编辑</button>
              <button class="btn btn-danger-outline" @click="removeProfile(prof.id)">删除</button>
            </div>
          </div>
        </div>

        <!-- Connectivity Diagnostic Report Banner -->
        <div v-if="testReport" class="diag-box" :class="{ ok: testReport.ok, err: !testReport.ok }">
          <div class="diag-head">
            <strong>
              {{ testReport.ok ? '网络连通性检测通过' : '网络连通性诊断异常' }} · {{ testReport.stage }}
            </strong>
            <span>{{ testReport.summary }}</span>
          </div>
          <div class="diag-detail">{{ testReport.diagnostic_detail }}</div>
          <div v-if="testReport.available_models.length" class="diag-models">
            可用模型参考：{{ testReport.available_models.slice(0, 8).join('、') }}
          </div>
        </div>

        <!-- Add / Edit API Form -->
        <div v-if="showForm" class="pref-card api-form">
          <h3>{{ editingId ? '修改外部 API 配置' : '添加外部 API 配置（OpenAI 兼容接口）' }}</h3>
          <div class="form-grid">
            <label class="f-col">
              <span>配置名称</span>
              <input v-model="form.name" class="input" placeholder="例如：DeepSeek / 通义千问 / OpenAI" />
            </label>
            <label class="f-col">
              <span>模型 ID (Model)</span>
              <input v-model="form.model_name" class="input" placeholder="例如：deepseek-chat / qwen-plus / gpt-4o" />
            </label>
            <label class="f-col f-span">
              <span>Base URL</span>
              <input v-model="form.base_url" class="input" placeholder="例如：https://api.deepseek.com/v1" />
            </label>
            <label class="f-col f-span">
              <span>API Key{{ editingId ? '（留空则保留原密钥）' : '' }}</span>
              <input v-model="form.api_key" type="password" class="input" placeholder="sk-..." />
            </label>
          </div>
          <div class="form-foot">
            <button class="btn" :disabled="testingRaw" @click="runRawTest">
              {{ testingRaw ? '正在测试连通性...' : '先测试连通性' }}
            </button>
            <button class="btn" @click="showForm = false">取消</button>
            <button class="btn btn-primary" :disabled="savingProfile" @click="submitProfile">
              {{ savingProfile ? '保存中...' : '保存配置' }}
            </button>
          </div>
        </div>
      </section>

      <!-- GPU VRAM On-Demand Management -->
      <section class="section">
        <h2>GPU 显存按需调度与释放</h2>
        <div class="pref-card">
          <div class="pref-row">
            <div>
              <div class="row-title">
                当前显存状态：
                <strong :class="{ 'ok-txt': !store.systemStatus?.vram_sleeping }">
                  {{ store.systemStatus?.vram_sleeping ? '已休眠释放显存' : '热加载运行中' }}
                </strong>
              </div>
              <div class="row-sub">
                关闭或闲置时自动卸载版面引擎、休眠 vLLM 并释放 Ollama 显存；下次识别自动唤醒（约耗时 1-4 秒）。
              </div>
            </div>
            <button class="btn btn-primary" :disabled="releasingVram" @click="releaseNow">
              <Icon name="cpu" :size="17" />
              {{ releasingVram ? '释放中...' : '立即释放显存' }}
            </button>
          </div>

          <div v-if="vramMsg" class="vram-msg">{{ vramMsg }}</div>

          <div class="pref-row">
            <label class="toggle-row">
              <input
                type="checkbox"
                :checked="store.systemStatus?.auto_release_vram ?? true"
                @change="onToggleAutoRelease"
              />
              <span>无任务闲置及关闭前端页面时自动释放显存</span>
            </label>

            <select
              class="select"
              :value="store.systemStatus?.vram_idle_seconds ?? 180"
              @change="onChangeIdleSec"
            >
              <option :value="60">闲置 1 分钟后释放</option>
              <option :value="180">闲置 3 分钟后释放</option>
              <option :value="300">闲置 5 分钟后释放</option>
              <option :value="600">闲置 10 分钟后释放</option>
            </select>
          </div>
        </div>
      </section>

      <!-- OCR & Reading Preferences -->
      <section class="section">
        <h2>OCR 服务状态与排版偏好</h2>
        <div class="cards-grid">
          <div class="stat-card active">
            <div class="card-top">
              <span class="card-title">PaddleOCR-VL-1.8</span>
              <span class="tag-pill">BF16</span>
            </div>
            <div class="card-val">
              {{ store.systemStatus?.vllm_connected ? 'OCR 识别在线' : '按需休眠/待命' }}
            </div>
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
              <option value="serif">宋体（思源宋体）</option>
              <option value="sans">黑体（思源黑体）</option>
              <option value="kai">楷体雅韵</option>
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
      </section>
    </div>
  </main>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import Icon from './Icon.vue'
import { useOcrStore } from '@/stores/ocrStore'
import type { AIProfile, AIProfileTestResult } from '@/types/ocr'

const store = useOcrStore()

const activeId = computed(() => store.systemStatus?.active_ai_profile_id || 'local')

const showForm = ref(false)
const editingId = ref<string | null>(null)
const savingProfile = ref(false)
const testingId = ref<string | null>(null)
const testingRaw = ref(false)
const testReport = ref<AIProfileTestResult | null>(null)
const releasingVram = ref(false)
const vramMsg = ref('')

const form = reactive({
  name: '',
  base_url: '',
  api_key: '',
  model_name: '',
})

function openNewProfile() {
  editingId.value = null
  form.name = ''
  form.base_url = ''
  form.api_key = ''
  form.model_name = ''
  testReport.value = null
  showForm.value = true
}

function editProfile(prof: AIProfile) {
  editingId.value = prof.id
  form.name = prof.name
  form.base_url = prof.base_url
  form.api_key = ''
  form.model_name = prof.model_name
  testReport.value = null
  showForm.value = true
}

async function submitProfile() {
  if (!form.name.trim() || !form.base_url.trim() || !form.model_name.trim()) {
    store.showError('请填写配置名称、Base URL 与模型 ID')
    return
  }
  savingProfile.value = true
  try {
    await store.saveAiProfile(
      {
        name: form.name,
        base_url: form.base_url,
        api_key: form.api_key,
        model_name: form.model_name,
      },
      editingId.value || undefined
    )
    showForm.value = false
  } catch (err: any) {
    store.showError(err?.message || '保存配置失败')
  } finally {
    savingProfile.value = false
  }
}

async function switchProfile(id: string) {
  try {
    await store.activateAiProfile(id)
  } catch (err: any) {
    store.showError(err?.message || '切换模型失败')
  }
}

async function removeProfile(id: string) {
  if (!window.confirm('确认删除此 API 配置？')) return
  await store.deleteAiProfile(id)
}

async function runRawTest() {
  testingRaw.value = true
  try {
    testReport.value = await store.testAiProfile({
      base_url: form.base_url,
      api_key: form.api_key,
      model_name: form.model_name,
    })
  } finally {
    testingRaw.value = false
  }
}

async function runSavedTest(id: string) {
  testingId.value = id
  try {
    testReport.value = await store.testAiProfile({ base_url: '', api_key: '', model_name: '' }, id)
  } finally {
    testingId.value = null
  }
}

async function releaseNow() {
  releasingVram.value = true
  vramMsg.value = ''
  try {
    const res = await store.releaseVramNow()
    vramMsg.value = res.message
  } catch (err: any) {
    vramMsg.value = err?.message || '显存释放失败'
  } finally {
    releasingVram.value = false
  }
}

async function onToggleAutoRelease(ev: Event) {
  const checked = (ev.target as HTMLInputElement).checked
  await store.updateSystemPrefs({ auto_release_vram: checked })
}

async function onChangeIdleSec(ev: Event) {
  const sec = Number((ev.target as HTMLSelectElement).value)
  await store.updateSystemPrefs({ vram_idle_seconds: sec })
}
</script>

<style scoped>
.settings-view {
  flex: 1;
  min-width: 0;
  min-height: 0;
  overflow-y: auto;
  background: var(--c-panel);
  padding: clamp(22px, 3.5vw, 44px);
}

.settings-inner {
  max-width: 1080px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 32px;
}

.section {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.sec-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.profiles-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 14px;
}
.prof-card {
  padding: 16px 18px;
  border-radius: 12px;
  border: 1px solid var(--c-border);
  background: var(--c-panel);
  box-shadow: var(--shadow-sm);
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.prof-card.active {
  border-color: var(--c-accent);
  background: #fafbff;
  box-shadow: 0 4px 16px rgba(49, 81, 216, 0.1);
}
.prof-top {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 10px;
}
.min-w0 {
  min-width: 0;
}
.prof-name {
  font-weight: 700;
  color: var(--c-text);
}
.prof-sub {
  color: var(--c-text-3);
  word-break: break-all;
}
.prof-diag {
  margin-top: 6px;
}
.prof-diag.ok {
  color: #1971c2;
}
.prof-diag.error {
  color: var(--c-danger);
}
.active-badge {
  padding: 2px 10px;
  border-radius: 999px;
  background: var(--c-accent);
  color: #fff;
  font-weight: 600;
  flex-shrink: 0;
}
.prof-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.btn-danger-outline {
  color: var(--c-danger);
  border-color: rgba(201, 42, 42, 0.35);
}

.diag-box {
  padding: 14px 18px;
  border-radius: 12px;
  border: 1px solid var(--c-border);
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.diag-box.ok {
  background: #f0f9ff;
  border-color: #74c0fc;
}
.diag-box.err {
  background: #fff5f5;
  border-color: #ffa8a8;
  color: #9b1c1c;
}
.diag-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.diag-models {
  color: var(--c-text-2);
}

.api-form {
  background: var(--c-panel) !important;
  border-color: var(--c-accent-line) !important;
}
.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.f-col {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.f-col span {
  font-weight: 600;
  color: var(--c-text-2);
}
.f-span {
  grid-column: span 2;
}
.form-foot {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  flex-wrap: wrap;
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
  gap: 10px;
}
.stat-card.active {
  border-color: var(--c-accent);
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
  border-radius: 6px;
  background: var(--c-accent-soft);
  color: var(--c-accent);
  font-weight: 600;
}
.card-val {
  color: var(--c-text-2);
}

.pref-card {
  padding: 18px 20px;
  border-radius: 12px;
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
.row-title {
  font-weight: 600;
}
.row-sub {
  color: var(--c-text-3);
  margin-top: 4px;
}
.ok-txt {
  color: var(--c-accent);
}
.vram-msg {
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--c-accent-soft);
  color: var(--c-accent);
}
.toggle-row {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}
.toggle-row input {
  width: 18px;
  height: 18px;
}

@media (max-width: 640px) {
  .form-grid {
    grid-template-columns: 1fr;
  }
  .f-span {
    grid-column: span 1;
  }
}
</style>
