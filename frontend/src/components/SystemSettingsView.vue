<template>
  <main class="settings-view">
    <div class="settings-inner">
      <!-- Top Full-Width Header & Live Telemetry Strip -->
      <header class="overview-bar">
        <div class="overview-title">
          <h1>系统与模型设置中心</h1>
          <p class="overview-sub">公网内网穿透 · 访问安全门禁 · AI 引擎调度 · GPU 显存监控 · 后台日志诊断</p>
        </div>
        <div class="overview-pills">
          <div class="ov-pill">
            <span class="ov-k">公网穿透</span>
            <strong :class="{ 'ok-txt': tunnelInfo?.running }">
              {{ tunnelInfo?.running ? (tunnelInfo.mode === 'named' ? '正式域名在线' : '临时隧道在线') : '未启动' }}
            </strong>
          </div>
          <div class="ov-pill">
            <span class="ov-k">本项目显存</span>
            <strong :class="{ 'ok-txt': (vramInfo?.project_used_mb ?? 0) === 0 }">
              {{ vramInfo ? `${vramInfo.project_used_mb} MiB` : '检测中...' }}
            </strong>
          </div>
          <div class="ov-pill">
            <span class="ov-k">OCR 引擎</span>
            <strong :class="{ 'ok-txt': store.systemStatus?.vllm_connected }">
              {{ store.systemStatus?.vllm_connected ? 'vLLM 在线' : '按需待命' }}
            </strong>
          </div>
        </div>
      </header>

      <!-- Row 1: Public Tunnel & Access Security (Full-Width 2-Column Balanced Grid) -->
      <div class="split-2col">
        <section class="panel-card">
          <div class="card-head">
            <div>
              <h2>公网内网穿透配置</h2>
              <p class="card-sub">绑定 Cloudflare 隧道与自定义域名访问</p>
            </div>
            <button class="btn btn-sm" :disabled="tunnelLoading" @click="fetchTunnel">
              <Icon name="refresh" :size="15" />
              {{ tunnelLoading ? '刷新中...' : '刷新状态' }}
            </button>
          </div>

          <div class="status-banner">
            <span class="status-dot" :class="{ on: tunnelInfo?.running }" />
            <div class="status-txt">
              <div class="row-title">
                当前状态：
                <strong :class="{ 'ok-txt': tunnelInfo?.running }">
                  {{ tunnelInfo?.running ? (tunnelInfo.mode === 'named' ? '已绑定正式域名隧道' : '临时公网隧道在线') : '未启动' }}
                </strong>
              </div>
              <div class="row-sub">
                公网访问地址：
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
              <span>目标域名（接入 Cloudflare 后生效）</span>
              <input v-model="tunnelForm.custom_domain" class="input" placeholder="humtextai.xyz" />
            </label>
            <label class="f-col">
              <span>Cloudflare Tunnel Token（留空则用临时隧道）</span>
              <input
                v-model="tunnelForm.cf_tunnel_token"
                type="password"
                class="input"
                :placeholder="tunnelInfo?.has_token ? '已配置 Token，如需更换请粘贴新 Token...' : '粘贴 Zero Trust Tunnel Token...'"
              />
            </label>
          </div>

          <div class="card-foot">
            <span v-if="tunnelMsg" class="sec-tip">{{ tunnelMsg }}</span>
            <div class="foot-btn-group">
              <button
                v-if="tunnelInfo?.has_token"
                type="button"
                class="btn btn-sm"
                :disabled="tunnelSaving"
                @click="saveTunnel(true)"
              >
                切回临时隧道
              </button>
              <button type="button" class="btn btn-sm btn-primary" :disabled="tunnelSaving" @click="saveTunnel(false)">
                {{ tunnelSaving ? '应用中...' : '保存并切换穿透隧道' }}
              </button>
            </div>
          </div>
        </section>

        <section class="panel-card">
          <div class="card-head">
            <div>
              <h2>工作台访问安全与密码</h2>
              <p class="card-sub">保护公网/内网入口，防止未授权调用模型资源</p>
            </div>
            <span class="status-pill" :class="{ on: store.authRequired }">
              {{ store.authRequired ? '密码门禁已开启' : '免密访问' }}
            </span>
          </div>

          <div class="pw-grid">
            <label v-if="store.authRequired" class="f-col pw-full">
              <span>当前访问密码</span>
              <input v-model="pwForm.current" type="password" class="input" placeholder="输入当前访问密码..." />
            </label>
            <label class="f-col">
              <span>新登录密码（至少 6 位）</span>
              <input v-model="pwForm.next" type="password" class="input" placeholder="设置新密码..." />
            </label>
            <label class="f-col">
              <span>确认新密码</span>
              <input v-model="pwForm.confirm" type="password" class="input" placeholder="再次输入新密码..." />
            </label>
          </div>

          <div class="card-foot">
            <span v-if="pwMsg" class="sec-tip" :class="{ err: pwErr }">{{ pwMsg }}</span>
            <div class="foot-btn-group">
              <button type="button" class="btn btn-sm btn-primary" :disabled="pwSaving" @click="submitChangePassword">
                {{ pwSaving ? '保存中...' : '更新访问密码' }}
              </button>
            </div>
          </div>
        </section>
      </div>

      <!-- Row 2: AI Model Switcher (Full-Width Multi-Column Panel) -->
      <section class="panel-card">
        <div class="card-head">
          <div>
            <h2>AI 模型切换中心（翻译 · 摘要 · RAG 问答）</h2>
            <p class="card-sub">支持本地 Ollama 多语种模型与外部 OpenAI 兼容 API 一键热切换</p>
          </div>
          <button class="btn btn-sm btn-primary" @click="openNewProfile">
            <Icon name="plus" :size="15" />
            新增外部 API 配置
          </button>
        </div>

        <div class="profiles-grid">
          <!-- Built-in Local Engine Card -->
          <div class="prof-card" :class="{ active: activeId === 'local' }">
            <div class="prof-top">
              <div class="min-w0">
                <div class="prof-name">服务器本地多语种引擎</div>
                <div class="prof-tags">
                  <span class="model-tag">翻译：{{ store.systemStatus?.translate_model || 'hy-mt1.5:7b' }}</span>
                  <span class="model-tag">问答/摘要：{{ store.systemStatus?.llm_model || 'qwen3:4b' }}</span>
                </div>
              </div>
              <span v-if="activeId === 'local'" class="active-badge">当前启用</span>
            </div>
            <div class="prof-actions">
              <button
                class="btn btn-sm"
                :class="{ 'btn-primary': activeId !== 'local' }"
                :disabled="activeId === 'local'"
                @click="switchProfile('local')"
              >
                {{ activeId === 'local' ? '使用中' : '切换为本地模型' }}
              </button>
              <button class="btn btn-sm" :disabled="testingId === 'local'" @click="runSavedTest('local')">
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
                class="btn btn-sm"
                :class="{ 'btn-primary': !prof.is_active }"
                :disabled="prof.is_active"
                @click="switchProfile(prof.id)"
              >
                {{ prof.is_active ? '使用中' : '切换启用' }}
              </button>
              <button class="btn btn-sm" :disabled="testingId === prof.id" @click="runSavedTest(prof.id)">
                {{ testingId === prof.id ? '检测中...' : '连通检测' }}
              </button>
              <button class="btn btn-sm" @click="editProfile(prof)">编辑</button>
              <button class="btn btn-sm btn-danger-outline" @click="removeProfile(prof.id)">删除</button>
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
        <div v-if="showForm" class="sub-box api-form">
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
            <label class="f-col">
              <span>Base URL</span>
              <input v-model="form.base_url" class="input" placeholder="例如：https://api.deepseek.com/v1" />
            </label>
            <label class="f-col">
              <span>API Key{{ editingId ? '（留空则保留原密钥）' : '' }}</span>
              <input v-model="form.api_key" type="password" class="input" placeholder="sk-..." />
            </label>
          </div>
          <div class="card-foot">
            <span />
            <div class="foot-btn-group">
              <button class="btn btn-sm" :disabled="testingRaw" @click="runRawTest">
                {{ testingRaw ? '测试中...' : '测试连通性' }}
              </button>
              <button class="btn btn-sm" @click="showForm = false">取消</button>
              <button class="btn btn-sm btn-primary" :disabled="savingProfile" @click="submitProfile">
                {{ savingProfile ? '保存中...' : '保存配置' }}
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- Row 3: GPU VRAM Monitor + OCR Engine & Preferences (Full-Width 2-Column Split) -->
      <div class="split-gpu-pref">
        <section class="panel-card">
          <div class="card-head">
            <div>
              <h2>GPU 显存进程监控与释放</h2>
              <p class="card-sub">实时观测各模型显存占用，支持单项释放与无操作自动休眠</p>
            </div>
            <div class="head-btn-group">
              <button class="btn btn-sm" :disabled="vramLoading" @click="fetchVram">
                <Icon name="refresh" :size="15" />
                {{ vramLoading ? '查询中...' : '刷新进程' }}
              </button>
              <button class="btn btn-sm btn-primary" :disabled="releasingVram" @click="releaseScope('all')">
                <Icon name="cpu" :size="15" />
                {{ releasingVram ? '释放中...' : '一键释放全部显存' }}
              </button>
            </div>
          </div>

          <div v-if="vramInfo" class="vram-meter-box">
            <div class="vram-summary-strip">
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
            <div class="vram-bar">
              <i
                :style="{
                  width: `${Math.min(100, Math.round((vramInfo.gpu_used_mb / Math.max(1, vramInfo.gpu_total_mb)) * 100))}%`,
                }"
              />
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

          <div class="auto-rel-box">
            <div class="pref-row">
              <label class="toggle-row">
                <input
                  type="checkbox"
                  :checked="store.systemStatus?.auto_release_vram ?? true"
                  @change="onToggleAutoRelease"
                />
                <span>无任务闲置及关闭全部网页约 18 秒后自动释放全部显存（当前：{{ store.systemStatus?.vram_sleeping ? '已休眠 0 MiB' : '按需运行' }}）</span>
              </label>

              <select
                class="select compact-select"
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

        <!-- Admin-Only Registered User & Tenant Isolation Management -->
        <section class="panel-card">
          <div class="card-head">
            <div>
              <h2>注册用户与个人图书馆隔离管理</h2>
              <p class="card-sub">各账号图书馆、会话与检索依据相互隔离；管理员可停用/恢复异常账号</p>
            </div>
            <button class="btn btn-sm" :disabled="usersLoading" @click="fetchUsers">
              <Icon name="refresh" :size="15" />
              {{ usersLoading ? '刷新中...' : '刷新列表' }}
            </button>
          </div>
          <div class="users-list">
            <div v-for="u in usersList" :key="u.id" class="user-row">
              <div class="user-row-main">
                <strong>{{ u.username }}</strong>
                <span class="u-role" :class="u.role">{{ u.role === 'admin' ? '管理员' : '普通用户' }}</span>
                <span class="u-status" :class="{ off: !u.is_active }">
                  {{ u.is_active ? '正常' : '已停用' }}
                </span>
              </div>
              <div class="user-row-meta">
                <span>个人文档：{{ u.doc_count ?? 0 }} 份</span>
                <span v-if="u.created_at">注册：{{ u.created_at.slice(0, 10) }}</span>
              </div>
              <button
                v-if="u.id !== store.currentUser?.id"
                type="button"
                class="btn btn-sm"
                @click="toggleUserActive(u)"
              >
                {{ u.is_active ? '停用' : '启用' }}
              </button>
            </div>
          </div>
        </section>

        <section class="panel-card">
          <div class="card-head">
            <div>
              <h2>OCR 服务状态与排版偏好</h2>
              <p class="card-sub">识别管线并发参数与阅读区默认风格</p>
            </div>
          </div>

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

          <div class="pref-list">
            <div class="pref-row">
              <div>
                <div class="row-title">默认预处理模式</div>
                <div class="row-sub">新上传文档的默认图像矫正与增强策略</div>
              </div>
              <select v-model="store.preprocessMode" class="select compact-select">
                <option value="auto">自动判定</option>
                <option value="photo">拍摄图矫正</option>
                <option value="scan">扫描件增强</option>
                <option value="electronic">电子版渲染</option>
                <option value="none">保留原图</option>
              </select>
            </div>

            <div class="pref-row">
              <div>
                <div class="row-title">识别结果字体风格</div>
                <div class="row-sub">纯网页/系统内置字体，零额外下载占用</div>
              </div>
              <select v-model="store.reader.fontPreset" class="select compact-select">
                <option value="sans">现代无衬线黑体（推荐）</option>
                <option value="serif">典雅衬线宋体</option>
                <option value="kai">楷体雅韵</option>
              </select>
            </div>

            <div class="pref-row">
              <div>
                <div class="row-title">识别结果默认字号</div>
                <div class="row-sub">工作台 OCR 与译文阅读区基础字号</div>
              </div>
              <select v-model.number="store.reader.fontSizePt" class="select compact-select">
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

      <!-- Row 4: Backend Service & Task Logs (Full-Width Console Panel) -->
      <section class="panel-card">
        <div class="card-head">
          <div>
            <h2>后台运行日志与异常诊断</h2>
            <p class="card-sub">实时查看后端调度状态与各文档执行详情</p>
          </div>
          <div class="seg">
            <button :class="{ on: logTab === 'service' }" @click="logTab = 'service'">
              实时服务日志（{{ totalBufferedLogs }}）
            </button>
            <button :class="{ on: logTab === 'tasks' }" @click="logTab = 'tasks'">
              文档任务状态（{{ taskLogs.length }}）
            </button>
          </div>
        </div>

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
          <div class="head-btn-group">
            <button class="btn btn-sm" :disabled="logsLoading" @click="fetchLogs">
              <Icon name="refresh" :size="15" />
              {{ logsLoading ? '加载中' : '刷新' }}
            </button>
            <button class="btn btn-sm" @click="copyVisibleLogs">
              <Icon :name="logsCopied ? 'check' : 'copy'" :size="15" />
              {{ logsCopied ? '已复制' : '复制' }}
            </button>
            <button v-if="logTab === 'service'" class="btn btn-sm btn-danger-outline" @click="clearLogs">
              清空
            </button>
          </div>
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
      </section>
    </div>
  </main>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import Icon from './Icon.vue'
import { ocrApi } from '@/api/client'
import { useOcrStore } from '@/stores/ocrStore'
import type { AIProfile, AIProfileTestResult, AuthUser, SystemLogEntry, TaskLogRecord, TunnelStatus, VramOverview } from '@/types/ocr'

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

const usersList = ref<AuthUser[]>([])
const usersLoading = ref(false)

async function fetchUsers() {
  usersLoading.value = true
  try {
    usersList.value = await ocrApi.listUsers()
  } catch {
    // ignore
  } finally {
    usersLoading.value = false
  }
}

async function toggleUserActive(u: AuthUser) {
  try {
    await ocrApi.setUserActive(u.id, !u.is_active)
    await fetchUsers()
  } catch (err: any) {
    store.showError(err?.message || '操作失败')
  }
}

async function submitChangePassword() {
  pwErr.value = false
  pwMsg.value = ''
  if (pwForm.next.trim().length < 6) {
    pwErr.value = true
    pwMsg.value = '新密码长度不能少于 6 位'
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
  fetchUsers()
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
  background: var(--c-bg);
  padding: 20px 24px 36px;
}

.settings-inner {
  width: 100%;
  max-width: none;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.users-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 260px;
  overflow-y: auto;
}
.user-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  padding: 9px 12px;
  border-radius: 10px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
}
.user-row-main { display: flex; align-items: center; gap: 7px; }
.u-role {
  font-size: 11px; font-weight: 600; padding: 1px 7px; border-radius: 999px;
  background: #e2e8f0; color: #334155;
}
.u-role.admin { background: var(--c-accent-soft); color: var(--c-accent); }
.u-status { font-size: 11px; color: #15803d; font-weight: 600; }
.u-status.off { color: #b91c1c; }
.user-row-meta { display: flex; gap: 12px; font-size: 12px; color: var(--c-text-muted); margin-left: auto; }

.overview-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 18px 22px;
  border-radius: 14px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  box-shadow: var(--shadow-sm);
}

.overview-title h1 {
  font-size: 20px;
  font-weight: 700;
  margin: 0;
}

.overview-sub {
  margin: 4px 0 0;
  color: var(--c-text-3);
  font-size: 13px;
}

.overview-pills {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.ov-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 7px 14px;
  border-radius: 10px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  font-size: 13.5px;
}

.ov-k {
  color: var(--c-text-3);
}

.split-2col {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 20px;
  align-items: stretch;
}

.split-gpu-pref {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr);
  gap: 20px;
  align-items: stretch;
}

.panel-card {
  padding: 20px 22px;
  border-radius: 14px;
  border: 1px solid var(--c-border);
  background: var(--c-panel);
  box-shadow: var(--shadow-sm);
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}

.card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.card-head h2 {
  font-size: 16px;
  margin: 0;
}

.card-sub {
  margin: 3px 0 0;
  color: var(--c-text-3);
  font-size: 13px;
}

.head-btn-group,
.foot-btn-group {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.btn-sm {
  height: 34px;
  padding: 0 13px;
  font-size: 13.5px;
  box-shadow: none;
}

.status-banner {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  border-radius: 10px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
}

.status-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: #94a3b8;
  flex-shrink: 0;
}

.status-dot.on {
  background: #16a34a;
  box-shadow: 0 0 0 4px rgba(22, 163, 74, 0.14);
}

.status-txt {
  min-width: 0;
  flex: 1;
}

.status-pill {
  padding: 4px 11px;
  border-radius: 999px;
  background: var(--c-bg);
  color: var(--c-text-2);
  font-size: 12.5px;
  font-weight: 600;
  white-space: nowrap;
}

.status-pill.on {
  background: #ecfdf5;
  color: #15803d;
}

.pw-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  flex: 1;
}

.pw-full {
  grid-column: span 2;
}

.card-foot {
  margin-top: auto;
  padding-top: 12px;
  border-top: 1px solid var(--c-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.profiles-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(320px, 100%), 1fr));
  gap: 14px;
}

.prof-card {
  padding: 16px 18px;
  border-radius: 12px;
  border: 1px solid var(--c-border);
  background: var(--c-bg);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 14px;
}

.prof-card.active {
  border-color: var(--c-accent);
  background: #f8faff;
  box-shadow: 0 4px 14px rgba(49, 81, 216, 0.08);
}

.prof-top {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 10px;
}

.min-w0 {
  min-width: 0;
  flex: 1;
}

.prof-name {
  font-weight: 700;
  color: var(--c-text);
  font-size: 15px;
}

.prof-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}

.model-tag {
  display: inline-block;
  padding: 3px 9px;
  border-radius: 6px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  color: var(--c-text-2);
  font-size: 12.5px;
  word-break: break-all;
}

.prof-sub {
  margin-top: 4px;
  color: var(--c-text-3);
  font-size: 13px;
  word-break: break-all;
}

.prof-diag {
  margin-top: 6px;
  font-size: 12.5px;
}
.prof-diag.ok {
  color: #1971c2;
}
.prof-diag.error {
  color: var(--c-danger);
}

.active-badge {
  padding: 3px 10px;
  border-radius: 999px;
  background: var(--c-accent);
  color: #fff;
  font-size: 12px;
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
  font-size: 13.5px;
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

.sub-box {
  padding: 16px 18px;
  border-radius: 12px;
  border: 1px solid var(--c-accent-line);
  background: #f8faff;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.f-col {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}
.f-col span {
  font-weight: 600;
  color: var(--c-text-2);
  font-size: 13px;
}

.vram-meter-box {
  padding: 12px 14px;
  border-radius: 10px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.vram-bar {
  height: 8px;
  border-radius: 999px;
  background: var(--c-border);
  overflow: hidden;
}
.vram-bar > i {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, var(--c-accent), #5b6df2);
  transition: width 0.35s var(--ease);
}

.vram-summary-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 18px;
  font-size: 13.5px;
}
.vram-metric {
  display: inline-flex;
  align-items: center;
  gap: 5px;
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
  gap: 12px;
  padding: 11px 14px;
  border-radius: 10px;
  border: 1px solid var(--c-border);
  background: var(--c-bg);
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
  font-size: 14px;
}
.proc-badge {
  padding: 2px 9px;
  border-radius: 999px;
  background: var(--c-panel);
  color: var(--c-text-2);
  font-size: 12px;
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
  gap: 6px 12px;
  color: var(--c-text-3);
  font-size: 12.5px;
}
.proc-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}
.proc-mem {
  min-width: 70px;
  text-align: right;
  color: var(--c-text);
  font-size: 13.5px;
}

.auto-rel-box {
  margin-top: auto;
  padding: 12px 14px;
  border-radius: 10px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
}

.cards-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}
.stat-card {
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid var(--c-border);
  background: var(--c-bg);
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.stat-card.active {
  border-color: var(--c-accent-line);
  background: #f8faff;
}
.card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}
.card-title {
  font-weight: 700;
  font-size: 13.5px;
}
.tag-pill {
  padding: 1px 7px;
  border-radius: 6px;
  background: var(--c-accent-soft);
  color: var(--c-accent);
  font-size: 11.5px;
  font-weight: 600;
}
.card-val {
  color: var(--c-text-2);
  font-size: 13px;
}

.pref-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  flex: 1;
}

.pref-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
}
.compact-select {
  min-width: 190px;
}
.row-title {
  font-weight: 600;
  font-size: 14px;
}
.row-sub {
  color: var(--c-text-3);
  font-size: 12.5px;
  margin-top: 2px;
}
.ok-txt {
  color: var(--c-accent);
}
.vram-msg {
  padding: 9px 12px;
  border-radius: 8px;
  background: var(--c-accent-soft);
  color: var(--c-accent);
  font-size: 13.5px;
}
.toggle-row {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  font-size: 13.5px;
}
.toggle-row input {
  width: 17px;
  height: 17px;
  flex-shrink: 0;
}

.log-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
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
  height: 320px;
  overflow-y: auto;
  padding: 12px 14px;
  border-radius: 10px;
  background: #0f172a;
  color: #e2e8f0;
  font-family: var(--font-mono);
  font-size: 13px;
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
  min-width: 60px;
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
  max-height: 320px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.task-log-item {
  padding: 12px 14px;
  border-radius: 10px;
  background: var(--c-bg);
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
  font-size: 12.5px;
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
  font-size: 13px;
}
.task-err-detail {
  padding: 8px 10px;
  border-radius: 8px;
  background: #fee2e2;
  color: #991b1b;
  white-space: pre-wrap;
  word-break: break-word;
}
.tunnel-link {
  color: var(--c-accent);
  font-weight: 600;
  word-break: break-all;
}
.sec-tip {
  color: #15803d;
  font-size: 13.5px;
  font-weight: 600;
}
.sec-tip.err {
  color: var(--c-danger);
}

@media (max-width: 1160px) {
  .split-2col,
  .split-gpu-pref {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 640px) {
  .settings-view {
    padding: 12px 12px 28px;
  }
  .settings-inner {
    gap: 14px;
  }
  .overview-bar,
  .panel-card {
    padding: 14px 14px;
  }
  .form-grid,
  .pw-grid,
  .cards-grid {
    grid-template-columns: 1fr;
  }
  .pw-full {
    grid-column: span 1;
  }
  .compact-select,
  .log-lvl,
  .log-search {
    min-width: 0;
    width: 100%;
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
</style>
