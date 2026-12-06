<template>
  <main class="settings-view">
    <div class="settings-inner">
      <!-- Public Tunnel & Access Password Security -->
      <section class="section">
        <div class="sec-head">
          <h2>公网内网穿透与访问密码设置</h2>
          <button class="btn" :disabled="tunnelLoading" @click="fetchTunnel">
            <Icon name="refresh" :size="16" />
            {{ tunnelLoading ? '刷新中...' : '刷新穿透状态' }}
          </button>
        </div>

        <div class="pref-card">
          <div class="pref-row">
            <div>
              <div class="row-title">
                内网穿透状态：
                <strong :class="{ 'ok-txt': tunnelInfo?.running }">
                  {{ tunnelInfo?.running ? (tunnelInfo.mode === 'named' ? '已绑定正式域名隧道' : '临时公网隧道在线') : '未启动' }}
                </strong>
              </div>
              <div class="row-sub">
                当前公网地址：
                <a
                  v-if="tunnelInfo?.public_url"
                  :href="tunnelInfo.public_url"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="tunnel-link"
                >
                  {{ tunnelInfo.public_url }}
                </a>
                <span v-else>等待 Cloudflare 分配地址...</span>
              </div>
            </div>
          </div>

          <div class="form-grid">
            <label class="f-col">
              <span>目标域名（阿里云实名并接入 Cloudflare 后生效）</span>
              <input v-model="tunnelForm.custom_domain" class="input" placeholder="humtextai.xyz" />
            </label>
            <label class="f-col">
              <span>Cloudflare Tunnel Token（留空则使用临时快速隧道）</span>
              <input
                v-model="tunnelForm.cf_tunnel_token"
                type="password"
                class="input"
                :placeholder="tunnelInfo?.has_token ? '已配置 Token，如需更换请粘贴新 Token...' : '在 Cloudflare Zero Trust 创建隧道后粘贴 Token...'"
              />
            </label>
          </div>
          <div class="form-foot">
            <span v-if="tunnelMsg" class="sec-tip">{{ tunnelMsg }}</span>
            <button
              v-if="tunnelInfo?.has_token"
              type="button"
              class="btn"
              :disabled="tunnelSaving"
              @click="saveTunnel(true)"
            >
              切回临时隧道
            </button>
            <button type="button" class="btn btn-primary" :disabled="tunnelSaving" @click="saveTunnel(false)">
              {{ tunnelSaving ? '正在应用隧道...' : '保存并切换穿透隧道' }}
            </button>
          </div>
        </div>

        <div class="pref-card">
          <div class="row-title"><strong>修改工作台访问密码</strong></div>
          <div class="form-grid">
            <label v-if="store.authRequired" class="f-col">
              <span>当前访问密码</span>
              <input v-model="pwForm.current" type="password" class="input" placeholder="输入当前访问密码..." />
            </label>
            <label class="f-col">
              <span>新访问密码（至少 4 位）</span>
              <input v-model="pwForm.next" type="password" class="input" placeholder="设置新密码..." />
            </label>
            <label class="f-col">
              <span>确认新密码</span>
              <input v-model="pwForm.confirm" type="password" class="input" placeholder="再次输入新密码..." />
            </label>
          </div>
          <div class="form-foot">
            <span v-if="pwMsg" class="sec-tip" :class="{ err: pwErr }">{{ pwMsg }}</span>
            <button type="button" class="btn btn-primary" :disabled="pwSaving" @click="submitChangePassword">
              {{ pwSaving ? '保存中...' : '更新访问密码' }}
            </button>
          </div>
        </div>
      </section>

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
        <div class="sec-head">
          <h2>GPU 显存进程监控与释放</h2>
          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
            <button class="btn" :disabled="vramLoading" @click="fetchVram">
              <Icon name="refresh" :size="16" />
              {{ vramLoading ? '查询中...' : '刷新进程' }}
            </button>
            <button class="btn btn-primary" :disabled="releasingVram" @click="releaseScope('all')">
              <Icon name="cpu" :size="17" />
              {{ releasingVram ? '释放中...' : '一键释放全部显存' }}
            </button>
          </div>
        </div>

        <div class="pref-card">
          <div v-if="vramInfo" class="vram-summary-strip">
            <div class="vram-metric">
              <span>显卡设备：</span>
              <strong>{{ vramInfo.gpu_name || 'GPU' }}</strong>
            </div>
            <div class="vram-metric">
              <span>本项目占用：</span>
              <strong :class="{ 'ok-txt': vramInfo.project_used_mb === 0 }">
                {{ vramInfo.project_used_mb }} MiB
              </strong>
            </div>
            <div class="vram-metric">
              <span>整卡已用 / 总量：</span>
              <strong>{{ vramInfo.gpu_used_mb }} / {{ vramInfo.gpu_total_mb }} MiB（剩余 {{ vramInfo.gpu_free_mb }} MiB）</strong>
            </div>
          </div>

          <div class="vram-proc-list">
            <div
              v-for="(proc, idx) in vramInfo?.processes || []"
              :key="`${proc.container}-${proc.pid}-${idx}`"
              class="vram-proc-row"
            >
              <div class="proc-info">
                <div class="proc-title">
                  <strong>{{ proc.component }}</strong>
                  <span class="proc-badge" :class="proc.status">
                    {{ proc.status === 'running' ? '运行中' : proc.status === 'idle' ? '空闲待命' : '已休眠释放' }}
                  </span>
                </div>
                <div class="proc-meta">
                  <span>容器：{{ proc.container }}</span>
                  <span v-if="proc.pid">PID：{{ proc.pid }}</span>
                  <span>进程：{{ proc.process_name }}</span>
                  <span v-if="proc.model">模型：{{ proc.model }}</span>
                </div>
              </div>
              <div class="proc-actions">
                <strong class="proc-mem">{{ proc.memory_mb }} MiB</strong>
                <button
                  v-if="proc.releasable"
                  class="btn btn-sm"
                  :disabled="releasingVram"
                  @click="releaseScope(proc.scope as 'vllm' | 'layout' | 'ollama')"
                >
                  释放
                </button>
                <button
                  v-else-if="proc.scope === 'vllm' && proc.status === 'stopped'"
                  class="btn btn-sm"
                  :disabled="wakingVllm"
                  @click="wakeVllmNow"
                >
                  {{ wakingVllm ? '启动中...' : '唤醒' }}
                </button>
              </div>
            </div>
          </div>

          <div v-if="vramMsg" class="vram-msg">{{ vramMsg }}</div>

          <div class="pref-row">
            <div>
              <div class="row-title">
                关闭或闲置自动回收：
                <strong :class="{ 'ok-txt': store.systemStatus?.vram_sleeping }">
                  {{ store.systemStatus?.vram_sleeping ? '已休眠释放（0 MiB）' : '按需运行中' }}
                </strong>
              </div>
              <div class="row-sub">
                关闭所有网页标签约 18 秒后或达到闲置时长时，自动停止 vLLM 视觉容器、终止版面分析子进程并卸载 Ollama 大模型。
              </div>
            </div>
          </div>

          <div class="pref-row">
            <label class="toggle-row">
              <input
                type="checkbox"
                :checked="store.systemStatus?.auto_release_vram ?? true"
                @change="onToggleAutoRelease"
              />
              <span>无任务闲置及关闭全部网页时自动释放全部显存</span>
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

      <!-- Backend Service & Task Logs -->
      <section class="section">
        <div class="sec-head">
          <h2>后台运行日志与异常诊断</h2>
          <div class="log-tabs">
            <button
              class="btn"
              :class="{ 'btn-primary': logTab === 'service' }"
              @click="logTab = 'service'"
            >
              实时服务日志（{{ totalBufferedLogs }}）
            </button>
            <button
              class="btn"
              :class="{ 'btn-primary': logTab === 'tasks' }"
              @click="logTab = 'tasks'"
            >
              文档任务状态记录（{{ taskLogs.length }}）
            </button>
          </div>
        </div>

        <div class="pref-card log-card">
          <div class="log-toolbar">
            <select v-if="logTab === 'service'" v-model="logLevel" class="select log-lvl" @change="fetchLogs">
              <option value="ALL">全部级别</option>
              <option value="ERROR">仅错误 (ERROR)</option>
              <option value="WARN_PLUS">警告及以上</option>
              <option value="WARNING">仅警告 (WARNING)</option>
              <option value="INFO">运行信息 (INFO)</option>
            </select>
            <input
              v-model="logQuery"
              class="input log-search"
              placeholder="过滤关键词（如文件名、timed out、vLLM、error...）"
              @keyup.enter="fetchLogs"
            />
            <label v-if="logTab === 'service'" class="toggle-row">
              <input v-model="autoRefreshLogs" type="checkbox" />
              <span>每 3 秒自动刷新</span>
            </label>
            <button class="btn" :disabled="logsLoading" @click="fetchLogs">
              <Icon name="refresh" :size="16" />
              {{ logsLoading ? '加载中' : '刷新' }}
            </button>
            <button class="btn" @click="copyVisibleLogs">
              <Icon :name="logsCopied ? 'check' : 'copy'" :size="16" />
              {{ logsCopied ? '已复制' : '复制' }}
            </button>
            <button v-if="logTab === 'service'" class="btn btn-danger-outline" @click="clearLogs">
              清空
            </button>
          </div>

          <!-- Live Ring-Buffer Service Logs -->
          <div v-if="logTab === 'service'" ref="logBoxRef" class="log-console">
            <div v-if="!logEntries.length" class="log-empty">暂无匹配的后台日志记录</div>
            <div
              v-for="entry in logEntries"
              :key="entry.seq"
              class="log-line"
              :class="`lvl-${entry.level.toLowerCase()}`"
            >
              <span class="log-ts">{{ entry.timestamp }}</span>
              <span class="log-lvl-tag">{{ entry.level }}</span>
              <span class="log-mod">[{{ entry.logger }}]</span>
              <span class="log-msg">{{ entry.message }}</span>
            </div>
          </div>

          <!-- Document Task Execution & Error Summary -->
          <div v-else class="task-log-list">
            <div v-if="!filteredTaskLogs.length" class="log-empty-light">暂无匹配的任务记录</div>
            <div v-for="t in filteredTaskLogs" :key="t.id" class="task-log-item" :class="t.status">
              <div class="task-log-top">
                <strong class="task-name">{{ t.filename }}</strong>
                <span class="task-badge" :class="t.status">{{ t.stage || t.status }}</span>
              </div>
              <div class="task-log-meta">
                <span>页数：{{ t.processed_pages }} / {{ t.page_count }} 页</span>
                <span>翻译：{{ t.translation_status }}</span>
                <span>更新：{{ t.updated_at.replace('T', ' ').slice(0, 19) }}</span>
              </div>
              <div v-if="t.error_message" class="task-err-detail">
                异常原因：{{ t.error_message }}
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  </main>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import Icon from './Icon.vue'
import { ocrApi } from '@/api/client'
import { useOcrStore } from '@/stores/ocrStore'
import type { AIProfile, AIProfileTestResult, SystemLogEntry, TaskLogRecord, TunnelStatus, VramOverview } from '@/types/ocr'

const store = useOcrStore()

const activeId = computed(() => store.systemStatus?.active_ai_profile_id || 'local')

const tunnelInfo = ref<TunnelStatus | null>(null)
const tunnelLoading = ref(false)
const tunnelSaving = ref(false)
const tunnelMsg = ref('')
const tunnelForm = reactive({
  custom_domain: 'humtextai.xyz',
  cf_tunnel_token: '',
})

const pwForm = reactive({
  current: '',
  next: '',
  confirm: '',
})
const pwSaving = ref(false)
const pwMsg = ref('')
const pwErr = ref(false)

const showForm = ref(false)
const editingId = ref<string | null>(null)
const savingProfile = ref(false)
const testingId = ref<string | null>(null)
const testingRaw = ref(false)
const testReport = ref<AIProfileTestResult | null>(null)
const releasingVram = ref(false)
const wakingVllm = ref(false)
const vramLoading = ref(false)
const vramInfo = ref<VramOverview | null>(null)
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

async function fetchVram() {
  vramLoading.value = true
  try {
    vramInfo.value = await ocrApi.getVramStatus()
  } catch {
    // ignore background poll error
  } finally {
    vramLoading.value = false
  }
}

async function releaseScope(scope: 'all' | 'vllm' | 'layout' | 'ollama') {
  releasingVram.value = true
  vramMsg.value = ''
  try {
    const res = await store.releaseVramNow(scope)
    vramMsg.value = res.message
    await fetchVram()
  } catch (err: any) {
    vramMsg.value = err?.message || '显存释放失败'
  } finally {
    releasingVram.value = false
  }
}

async function wakeVllmNow() {
  wakingVllm.value = true
  vramMsg.value = ''
  try {
    store.systemStatus = await ocrApi.wakeVllm()
    vramMsg.value = 'OCR 视觉引擎已唤醒就绪'
    await fetchVram()
  } catch (err: any) {
    vramMsg.value = err?.message || '唤醒失败'
  } finally {
    wakingVllm.value = false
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

// --- Backend Logs Viewer ---
const logTab = ref<'service' | 'tasks'>('service')
const logLevel = ref('ALL')
const logQuery = ref('')
const logEntries = ref<SystemLogEntry[]>([])
const taskLogs = ref<TaskLogRecord[]>([])
const totalBufferedLogs = ref(0)
const logsLoading = ref(false)
const logsCopied = ref(false)
const autoRefreshLogs = ref(true)
const logBoxRef = ref<HTMLElement | null>(null)
let logTimer: number | null = null

const filteredTaskLogs = computed(() => {
  const kw = logQuery.value.trim().toLowerCase()
  if (!kw) return taskLogs.value
  return taskLogs.value.filter(
    (t) =>
      t.filename.toLowerCase().includes(kw) ||
      t.stage.toLowerCase().includes(kw) ||
      t.error_message.toLowerCase().includes(kw)
  )
})

async function fetchLogs() {
  logsLoading.value = true
  try {
    const res = await ocrApi.getSystemLogs({
      limit: 250,
      level: logLevel.value,
      q: logQuery.value.trim(),
    })
    logEntries.value = res.entries
    totalBufferedLogs.value = res.total_buffered
    taskLogs.value = res.task_records
    await nextTick()
    if (logBoxRef.value && logTab.value === 'service') {
      logBoxRef.value.scrollTop = logBoxRef.value.scrollHeight
    }
  } catch (err: any) {
    store.showError(err?.message || '获取后台日志失败')
  } finally {
    logsLoading.value = false
  }
}

async function clearLogs() {
  await ocrApi.clearSystemLogs()
  await fetchLogs()
}

async function copyVisibleLogs() {
  const text =
    logTab.value === 'service'
      ? logEntries.value.map((e) => `${e.timestamp} [${e.level}] ${e.logger}: ${e.message}`).join('\n')
      : filteredTaskLogs.value
          .map(
            (t) =>
              `${t.updated_at} | ${t.filename} | ${t.status} (${t.stage}) | ${t.processed_pages}/${t.page_count} | ${t.error_message}`
          )
          .join('\n')
  await navigator.clipboard.writeText(text || '无日志')
  logsCopied.value = true
  window.setTimeout(() => (logsCopied.value = false), 1500)
}

watch(autoRefreshLogs, (on) => {
  if (logTimer) {
    window.clearInterval(logTimer)
    logTimer = null
  }
  if (on) {
    logTimer = window.setInterval(fetchLogs, 3000)
  }
})

async function fetchTunnel() {
  tunnelLoading.value = true
  try {
    const res = await ocrApi.getTunnelStatus()
    tunnelInfo.value = res
    if (res.custom_domain) tunnelForm.custom_domain = res.custom_domain
  } catch {
    // ignore
  } finally {
    tunnelLoading.value = false
  }
}

async function saveTunnel(clearToken: boolean) {
  tunnelSaving.value = true
  tunnelMsg.value = ''
  try {
    const res = await ocrApi.updateTunnel({
      custom_domain: tunnelForm.custom_domain,
      cf_tunnel_token: clearToken ? '' : tunnelForm.cf_tunnel_token,
    })
    tunnelInfo.value = res
    if (clearToken) tunnelForm.cf_tunnel_token = ''
    tunnelMsg.value = res.mode === 'named' ? `已切换至正式域名隧道 (${res.custom_domain})` : `临时公网地址：${res.public_url || '启动中，请稍候刷新'}`
  } catch (err: any) {
    tunnelMsg.value = err?.message || '应用穿透配置失败'
  } finally {
    tunnelSaving.value = false
  }
}

async function submitChangePassword() {
  pwErr.value = false
  pwMsg.value = ''
  if (pwForm.next.trim().length < 4) {
    pwErr.value = true
    pwMsg.value = '新密码长度不能少于 4 位'
    return
  }
  if (pwForm.next !== pwForm.confirm) {
    pwErr.value = true
    pwMsg.value = '两次输入的新密码不一致'
    return
  }
  pwSaving.value = true
  try {
    await ocrApi.changePassword(pwForm.current, pwForm.next.trim())
    pwForm.current = ''
    pwForm.next = ''
    pwForm.confirm = ''
    store.authRequired = true
    store.authenticated = true
    pwMsg.value = '访问密码已更新并重新签发会话'
  } catch (err: any) {
    pwErr.value = true
    pwMsg.value = err?.message || '密码更新失败'
  } finally {
    pwSaving.value = false
  }
}

onMounted(() => {
  fetchTunnel()
  fetchVram()
  fetchLogs()
  if (autoRefreshLogs.value) {
    logTimer = window.setInterval(() => {
      fetchLogs()
      fetchVram()
    }, 4000)
  }
})

onUnmounted(() => {
  if (logTimer) window.clearInterval(logTimer)
})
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
  grid-template-columns: repeat(auto-fill, minmax(min(300px, 100%), 1fr));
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
  .settings-view {
    padding: 14px 12px 28px;
  }
  .settings-inner {
    gap: 20px;
  }
  .pref-card {
    padding: 14px 14px;
  }
  .form-grid {
    grid-template-columns: 1fr;
  }
  .f-span {
    grid-column: span 1;
  }
  .pref-row .select,
  .log-lvl,
  .log-search {
    min-width: 0;
    width: 100%;
  }
  .vram-summary-strip {
    gap: 8px 14px;
  }
  .vram-proc-row {
    flex-direction: column;
    align-items: stretch;
    gap: 10px;
  }
  .proc-actions {
    justify-content: space-between;
    width: 100%;
  }
  .proc-mem {
    min-width: 0;
    text-align: left;
  }
  .log-console {
    height: 260px;
    padding: 10px;
    font-size: 12px;
  }
}

.log-tabs {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.log-card {
  gap: 12px;
}
.log-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.log-lvl {
  min-width: 150px;
}
.log-search {
  flex: 1;
  min-width: 220px;
}
.log-console {
  height: 360px;
  overflow-y: auto;
  padding: 12px 14px;
  border-radius: 10px;
  background: #0f172a;
  color: #e2e8f0;
  font-family: var(--font-mono);
  font-size: 14pt;
  line-height: 1.55;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.log-empty,
.log-empty-light {
  padding: 24px;
  text-align: center;
  color: var(--c-text-3);
}
.log-line {
  white-space: pre-wrap;
  word-break: break-word;
}
.log-ts {
  color: #94a3b8;
  margin-right: 8px;
}
.log-lvl-tag {
  display: inline-block;
  min-width: 64px;
  font-weight: 700;
  margin-right: 6px;
}
.lvl-info .log-lvl-tag {
  color: #60a5fa;
}
.lvl-warning .log-lvl-tag {
  color: #fbbf24;
}
.lvl-error .log-lvl-tag,
.lvl-critical .log-lvl-tag {
  color: #f87171;
}
.lvl-error .log-msg,
.lvl-critical .log-msg {
  color: #fecaca;
}
.log-mod {
  color: #a5b4fc;
  margin-right: 8px;
}

.task-log-list {
  max-height: 360px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.task-log-item {
  padding: 12px 14px;
  border-radius: 10px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.task-log-item.failed {
  border-color: rgba(201, 42, 42, 0.4);
  background: #fff5f5;
}
.task-log-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.task-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.task-badge {
  padding: 2px 10px;
  border-radius: 999px;
  background: var(--c-accent-soft);
  color: var(--c-accent);
  font-weight: 600;
  white-space: nowrap;
}
.task-badge.failed {
  background: #fee2e2;
  color: var(--c-danger);
}
.task-log-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  color: var(--c-text-3);
}
.task-err-detail {
  padding: 8px 10px;
  border-radius: 8px;
  background: #fee2e2;
  color: #991b1b;
  white-space: pre-wrap;
  word-break: break-word;
}
.vram-summary-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
  padding: 10px 14px;
  border-radius: 10px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
}
.vram-metric {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.vram-proc-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.vram-proc-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid var(--c-border);
  background: #fff;
}
.proc-info {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.proc-title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.proc-badge {
  padding: 2px 9px;
  border-radius: 999px;
  background: var(--c-bg);
  color: var(--c-text-2);
  font-weight: 600;
}
.proc-badge.running {
  background: var(--c-accent-soft);
  color: var(--c-accent);
}
.proc-badge.stopped {
  background: #ecfdf5;
  color: #15803d;
}
.proc-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  color: var(--c-text-3);
}
.proc-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}
.proc-mem {
  min-width: 78px;
  text-align: right;
  color: var(--c-text);
}
.tunnel-link {
  color: var(--c-accent);
  font-weight: 600;
  word-break: break-all;
}
.sec-tip {
  margin-right: auto;
  color: #15803d;
  font-weight: 600;
}
.sec-tip.err {
  color: var(--c-danger);
}
</style>
