<template>
  <main class="auth-shell">
    <!-- Left Enterprise Brand & Security Showcase -->
    <section class="hero-col" aria-label="平台介绍与安全架构">
      <div class="hero-glow g1" />
      <div class="hero-glow g2" />

      <div class="hero-inner">
        <div class="hero-brand">
          <svg class="brand-svg" width="46" height="46" viewBox="0 0 36 36" fill="none" aria-hidden="true">
            <defs>
              <linearGradient id="wlHeroGrad" x1="2" y1="2" x2="34" y2="34" gradientUnits="userSpaceOnUse">
                <stop offset="0%" stop-color="#60a5fa" />
                <stop offset="55%" stop-color="#3b82f6" />
                <stop offset="100%" stop-color="#6366f1" />
              </linearGradient>
            </defs>
            <rect x="2" y="2" width="32" height="32" rx="9" fill="url(#wlHeroGrad)" />
            <path d="M10 11.5C10 10.67 10.67 10 11.5 10H18V26H11.5C10.67 26 10 25.33 10 24.5V11.5Z" fill="rgba(255,255,255,0.95)" />
            <path d="M19.5 10H24.5C25.33 10 26 10.67 26 11.5V19L20.5 26H19.5V10Z" fill="rgba(255,255,255,0.72)" />
            <circle cx="24" cy="23.5" r="2.5" fill="#bfdbfe" />
          </svg>
          <div>
            <div class="brand-kicker">WENLAN INTELLIGENCE</div>
            <h1>文澜智析</h1>
          </div>
        </div>

        <h2 class="hero-headline">
          跨语种文献智能解析<br />
          <span>与个人研究智能体工作台</span>
        </h2>
        <p class="hero-desc">
          面向多语种古籍、外文档案与学术文献的一站式文档理解平台。从高精度版面识别、原文双语互译到多轮跨语种 Agent 检索与知识图谱，为每位研究者构建独立安全的云端个人图书馆。
        </p>

        <div class="hero-cards">
          <div class="h-card">
            <div class="h-badge">01</div>
            <div>
              <strong>多语种版面 OCR 与双语对照</strong>
              <p>精准识别中、英、俄、德、法、越、高棉等多语种版面与插图，原文译文逐块定位。</p>
            </div>
          </div>
          <div class="h-card">
            <div class="h-badge">02</div>
            <div>
              <strong>研究智能体与力导向知识图谱</strong>
              <p>问题自动拆解、多轮缺口补召回、图文双语溯源与按需可视化关系网络。</p>
            </div>
          </div>
          <div class="h-card">
            <div class="h-badge">03</div>
            <div>
              <strong>租户级严格数据隔离保障</strong>
              <p>每人独立专属图书馆、独立会话与检索索引，受强制鉴权与加密会话保护。</p>
            </div>
          </div>
        </div>

        <div class="hero-trust">
          <span>PBKDF2 加密凭据</span>
          <i>·</i>
          <span>HttpOnly 安全会话</span>
          <i>·</i>
          <span>人机校验防刷</span>
          <i>·</i>
          <span>单租户隔离存储</span>
        </div>
      </div>
    </section>

    <!-- Right Clean Big-Tech Auth Card -->
    <section class="auth-col">
      <form class="auth-card" @submit.prevent="submit">
        <div class="card-top">
          <h2>{{ mode === 'login' ? '欢迎回来' : '创建您的个人图书馆' }}</h2>
          <p class="card-sub">
            {{ mode === 'login' ? '请使用已注册的文澜智析账号安全登录' : '完成人机校验与条约确认后，立即开通专属隔离文献库' }}
          </p>
        </div>

        <div class="mode-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            class="tab-btn"
            :class="{ active: mode === 'login' }"
            @click="switchMode('login')"
          >
            账号登录
          </button>
          <button
            type="button"
            role="tab"
            class="tab-btn"
            :class="{ active: mode === 'register' }"
            @click="switchMode('register')"
          >
            注册新账号
          </button>
        </div>

        <div class="fields-stack">
          <label class="field">
            <span>用户名</span>
            <input
              v-model="username"
              type="text"
              class="input f-input"
              :placeholder="mode === 'register' ? '3~32 位字母、数字、下划线、点或连字符' : '请输入您的用户名'"
              autocomplete="username"
              autofocus
            />
          </label>

          <label v-if="mode === 'register'" class="field">
            <span>显示名称 <em class="opt">（选填）</em></span>
            <input
              v-model="displayName"
              type="text"
              class="input f-input"
              placeholder="例如：林研究员"
              maxlength="40"
            />
          </label>

          <label class="field">
            <span>{{ mode === 'register' ? '设置登录密码（至少 6 位）' : '登录密码' }}</span>
            <div class="pw-row">
              <input
                v-model="password"
                :type="showPw ? 'text' : 'password'"
                class="input pw-input"
                :placeholder="mode === 'register' ? '建议使用字母+数字+符号组合' : '请输入登录密码'"
                :autocomplete="mode === 'register' ? 'new-password' : 'current-password'"
              />
              <button type="button" class="btn pw-toggle" @click="showPw = !showPw">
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
              placeholder="请再次输入登录密码"
              autocomplete="new-password"
            />
          </label>

          <!-- Alphanumeric Graphical CAPTCHA (Required for Registration) -->
          <div v-if="mode === 'register'" class="field">
            <span>人机安全校验（不区分大小写）</span>
            <div class="captcha-row">
              <input
                v-model="captchaCode"
                type="text"
                class="input cap-input"
                placeholder="输入右侧 5 位字符"
                maxlength="8"
                autocomplete="off"
              />
              <button
                type="button"
                class="cap-img-btn"
                title="点击刷新字母数字验证码"
                :disabled="captchaLoading"
                @click="loadCaptcha"
              >
                <img v-if="captchaImg" :src="captchaImg" alt="字母数字图形验证码" class="cap-img" />
                <span v-else class="cap-wait">{{ captchaLoading ? '加载中...' : '点击获取' }}</span>
              </button>
              <button
                type="button"
                class="btn cap-refresh-btn"
                title="换一张验证码"
                :disabled="captchaLoading"
                @click="loadCaptcha"
              >
                换一张
              </button>
            </div>
          </div>
        </div>

        <!-- Terms & Data Security Agreement -->
        <div v-if="mode === 'register'" class="terms-check-box">
          <label class="terms-chk-lbl">
            <input v-model="agreedTerms" type="checkbox" class="terms-chk" />
            <span>
              我已仔细阅读并同意
              <a href="#" class="legal-lnk" @click.prevent="openLegal('service')">《用户服务协议》</a>
              <a href="#" class="legal-lnk" @click.prevent="openLegal('privacy')">《隐私与数据安全声明》</a>
              及
              <a href="#" class="legal-lnk" @click.prevent="openLegal('liability')">《风险与责任边界条款》</a>
              （注册即视为同意上述约定）
            </span>
          </label>
        </div>

        <div v-if="localErr || store.authError" class="err-box" role="alert">
          {{ localErr || store.authError }}
        </div>

        <button type="submit" class="btn btn-primary btn-block login-btn" :disabled="store.authLoading || !canSubmit">
          {{
            store.authLoading
              ? mode === 'register'
                ? '正在安全校验并创建...'
                : '正在安全验证...'
              : mode === 'register'
                ? '同意条约并注册进入'
                : '安全登录'
          }}
        </button>

        <div class="legal-foot">
          <template v-if="mode === 'login'">
            登录或使用本平台即代表您已知悉并同意
            <a href="#" class="legal-lnk" @click.prevent="openLegal('service')">《用户服务协议》</a>、
            <a href="#" class="legal-lnk" @click.prevent="openLegal('privacy')">《隐私与数据安全声明》</a>
            与
            <a href="#" class="legal-lnk" @click.prevent="openLegal('liability')">《免责条款》</a>
          </template>
          <template v-else>
            无需绑定手机或邮箱 · 注册后系统即刻为您分配独立加密个人图书馆空间
          </template>
        </div>
      </form>
    </section>

    <!-- User Agreement, Privacy & Data Security Liability Modal -->
    <div v-if="legalModalOpen" class="legal-mask" @click="legalModalOpen = false">
      <article class="legal-dialog" @click.stop>
        <header class="legal-head">
          <div>
            <h3>文澜智析 · 用户条约、数据安全风险告知与责任声明</h3>
            <p class="legal-ver">生效版本：v2026.12 · 适用于 www.humtextai.xyz 及相关服务入口</p>
          </div>
          <button type="button" class="btn close-x" @click="legalModalOpen = false">×</button>
        </header>

        <div class="legal-tabs">
          <button
            type="button"
            class="ltab"
            :class="{ on: legalTab === 'service' }"
            @click="legalTab = 'service'"
          >
            1. 用户服务协议
          </button>
          <button
            type="button"
            class="ltab"
            :class="{ on: legalTab === 'privacy' }"
            @click="legalTab = 'privacy'"
          >
            2. 隐私与数据安全声明
          </button>
          <button
            type="button"
            class="ltab"
            :class="{ on: legalTab === 'liability' }"
            @click="legalTab = 'liability'"
          >
            3. 风险告知与责任边界
          </button>
        </div>

        <div class="legal-body">
          <section v-if="legalTab === 'service'" class="legal-sec">
            <h4>一、账号注册与访问权限规范</h4>
            <ul>
              <li><strong>实名独立空间：</strong>每位注册用户仅可操作与管理本人账号下的个人图书馆、文档解析任务及智能体问答会话。未注册或未登录访客无权访问任何业务数据。</li>
              <li><strong>密码与口令保管：</strong>用户应妥善保管用户名与登录密码（建议包含大小写字母、数字与特殊符号，长度不少于 8 位）。因用户泄露密码、使用弱口令或在公共设备上未退出登录所引发的账号风险由用户自行承担。</li>
              <li><strong>合理使用算力资源：</strong>严禁使用自动化脚本进行批量抢注、恶意压测、高频无意义占用 GPU/OCR/大模型算力或绕过接口限流。</li>
              <li><strong>内容合法合规承诺：</strong>用户承诺不上传、不传播任何违反法律法规、危害国家安全、涉密文件、淫秽暴力或侵犯他人知识产权与商业秘密的文档或图像。</li>
              <li><strong>管理处置权：</strong>如发现违规操作、恶意攻击或资源滥用，系统管理员有权在不事先通知的情况下暂停、限制或停用相关账号。</li>
            </ul>
          </section>

          <section v-else-if="legalTab === 'privacy'" class="legal-sec">
            <h4>二、多租户隔离架构与数据安全声明</h4>
            <ul>
              <li><strong>租户级逻辑与接口隔离：</strong>平台为每名注册用户建立独立的 `owner_id` 归属隔离机制；文档列表、原图/裁剪插图下载、批量导出、全文检索、RAG 语料库与对话记忆均强制校验账号归属权，不同用户之间严禁也无法互查个人图书馆内容。</li>
              <li><strong>凭据与会话安全：</strong>用户口令经加盐 PBKDF2-HMAC-SHA256 不可逆哈希保存，服务端不记录亦无法提供明文密码找回；会话令牌采用签名校验与 `HttpOnly` 安全策略保护，修改密码或账号停用后旧会话立即失效。</li>
              <li><strong>高敏数据上传禁令（重要）：</strong>虽然平台采取了 HTTPS 加密传输与多租户隔离措施，但本系统定位为学术/文献研究辅助平台，<strong>请勿上传国家秘密、工作秘密、未脱敏的个人身份证件/银行账户/医疗健康隐私、核心未公开商业机密等高敏感数据</strong>。</li>
              <li><strong>数据所有权：</strong>用户对其依法上传的原始文档及导出的解析结果保留原有合法权益，可随时在工作台内删除个人文档与问答会话记录。</li>
            </ul>
          </section>

          <section v-else class="legal-sec">
            <h4>三、网络安全风险告知与责任边界条款</h4>
            <ul>
              <li><strong>公网与网络环境风险：</strong>本服务通过互联网域名提供访问时，可能面临网络波动、运营商链路异常、CDN/隧道中断、浏览器本地环境被恶意插件劫持或第三方网络攻击等不可控因素。平台仅在合理可行的技术能力范围内尽到安全防护义务，无法对绝对“零风险”作出担保。</li>
              <li><strong>模型推理与外部 API 说明：</strong>文档识别、多语种翻译及全局 RAG 问答主要依托服务器本地多语种模型；当管理员配置并切换至第三方外部模型 API 时，当前问答所涉相关文本片段将加密发送至对应 API 提供商以完成推理。对隐私高度敏感的文献建议仅在确认本地离线推理模式下处理或提前脱敏。</li>
              <li><strong>AI 输出准确性免责：</strong>OCR 版面识别、跨语种翻译、知识图谱抽取及智能体问答内容均由人工智能模型生成，可能存在漏识、错译、实体关联偏差或幻觉输出，仅作辅助阅读与检索参考。<strong>用户在进行学术引用、论文撰写或决策前，必须核验原始文献图像与原文依据，并独立承担引用及发布责任。</strong></li>
              <li><strong>数据备份义务：</strong>平台按“现有技术状态（As-Is）”提供服务，不承诺对硬件故障、不可抗力、运维升级或意外存储损坏导致的数据丢失承担赔偿责任，<strong>请务必在本地妥善保留重要原始文献及导出成果的离线备份</strong>。</li>
            </ul>
          </section>
        </div>

        <footer class="legal-foot-bar">
          <button type="button" class="btn" @click="legalModalOpen = false">关闭</button>
          <button type="button" class="btn btn-primary" @click="acceptAndCloseLegal">
            我已阅读并同意上述全部条约
          </button>
        </footer>
      </article>
    </div>
  </main>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { ocrApi } from '@/api/client'
import { useOcrStore } from '@/stores/ocrStore'

const store = useOcrStore()
const mode = ref<'login' | 'register'>('login')
const username = ref('')
const displayName = ref('')
const password = ref('')
const confirmPassword = ref('')
const showPw = ref(false)
const agreedTerms = ref(false)
const captchaId = ref('')
const captchaImg = ref('')
const captchaCode = ref('')
const captchaLoading = ref(false)
const localErr = ref('')

const legalModalOpen = ref(false)
const legalTab = ref<'service' | 'privacy' | 'liability'>('service')

const canSubmit = computed(() => {
  if (!username.value.trim() || !password.value) return false
  if (mode.value === 'register') {
    if (!agreedTerms.value) return false
    if (!captchaCode.value.trim() || !captchaId.value) return false
    if (password.value !== confirmPassword.value) return false
  }
  return true
})

async function loadCaptcha() {
  captchaLoading.value = true
  try {
    const res = await ocrApi.getCaptcha()
    captchaId.value = res.captcha_id
    captchaImg.value = res.image_data_url
    captchaCode.value = ''
  } catch (err: any) {
    localErr.value = err?.message || '获取图形验证码失败，请稍后重试'
  } finally {
    captchaLoading.value = false
  }
}

function switchMode(next: 'login' | 'register') {
  mode.value = next
  localErr.value = ''
  store.authError = ''
  if (next === 'register' && !captchaId.value) {
    void loadCaptcha()
  }
}

function openLegal(tab: 'service' | 'privacy' | 'liability') {
  legalTab.value = tab
  legalModalOpen.value = true
}

function acceptAndCloseLegal() {
  agreedTerms.value = true
  legalModalOpen.value = false
}

async function submit() {
  localErr.value = ''
  store.authError = ''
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
    if (!captchaCode.value.trim() || !captchaId.value) {
      localErr.value = '请输入图形验证码'
      return
    }
    if (!agreedTerms.value) {
      localErr.value = '请先阅读并勾选同意用户服务协议与数据安全声明'
      return
    }
    const ok = await store.register(
      uname,
      password.value,
      displayName.value.trim(),
      captchaId.value,
      captchaCode.value.trim(),
      agreedTerms.value
    )
    if (ok) {
      password.value = ''
      confirmPassword.value = ''
      captchaCode.value = ''
    } else {
      await loadCaptcha()
    }
    return
  }

  const ok = await store.login(uname, password.value)
  if (ok) password.value = ''
}
</script>

<style scoped>
.auth-shell {
  min-height: 100vh;
  min-height: 100dvh;
  width: 100%;
  display: grid;
  grid-template-columns: minmax(420px, 1.08fr) minmax(420px, 0.92fr);
  background: #f8fafc;
}

/* Left Enterprise Showcase */
.hero-col {
  position: relative;
  overflow: hidden;
  background: linear-gradient(145deg, #090f24 0%, #111c44 48%, #1e3a8a 100%);
  color: #f8fafc;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 44px 48px;
}

.hero-glow {
  position: absolute;
  border-radius: 50%;
  filter: blur(70px);
  pointer-events: none;
}
.hero-glow.g1 {
  width: 360px;
  height: 360px;
  top: -80px;
  left: -60px;
  background: rgba(59, 130, 246, 0.34);
}
.hero-glow.g2 {
  width: 320px;
  height: 320px;
  bottom: -70px;
  right: -50px;
  background: rgba(99, 102, 241, 0.3);
}

.hero-inner {
  position: relative;
  z-index: 2;
  max-width: 540px;
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 22px;
}

.hero-brand {
  display: flex;
  align-items: center;
  gap: 14px;
}
.brand-svg {
  border-radius: 12px;
  box-shadow: 0 10px 26px rgba(37, 99, 235, 0.42);
  flex-shrink: 0;
}
.brand-kicker {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.16em;
  color: #93c5fd;
}
.hero-brand h1 {
  margin: 2px 0 0;
  font-size: 24px;
  font-weight: 800;
  letter-spacing: 0.03em;
  color: #fff;
}

.hero-headline {
  margin: 0;
  font-size: 30px;
  line-height: 1.28;
  font-weight: 800;
  color: #fff;
}
.hero-headline span {
  background: linear-gradient(90deg, #93c5fd, #c4b5fd);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}

.hero-desc {
  margin: 0;
  font-size: 14px;
  line-height: 1.72;
  color: rgba(226, 232, 240, 0.86);
}

.hero-cards {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.h-card {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 13px 15px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.14);
  backdrop-filter: blur(10px);
}
.h-badge {
  font-size: 11.5px;
  font-weight: 800;
  padding: 4px 8px;
  border-radius: 7px;
  background: rgba(96, 165, 250, 0.22);
  color: #bfdbfe;
  flex-shrink: 0;
}
.h-card strong {
  display: block;
  font-size: 13.5px;
  color: #fff;
  margin-bottom: 3px;
}
.h-card p {
  margin: 0;
  font-size: 12.2px;
  line-height: 1.5;
  color: rgba(226, 232, 240, 0.78);
}

.hero-trust {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding-top: 8px;
  border-top: 1px solid rgba(255, 255, 255, 0.14);
  font-size: 12px;
  color: #93c5fd;
}
.hero-trust i {
  font-style: normal;
  opacity: 0.5;
}

/* Right Auth Panel */
.auth-col {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 28px 32px;
  background:
    radial-gradient(60% 50% at 80% 15%, rgba(59, 130, 246, 0.08) 0%, transparent 70%),
    #f8fafc;
  overflow-y: auto;
}

.auth-card {
  width: min(440px, 100%);
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 18px;
  padding: 28px 28px 24px;
  box-shadow: 0 22px 54px rgba(15, 23, 42, 0.08);
  display: flex;
  flex-direction: column;
  gap: 15px;
}

.card-top h2 {
  margin: 0;
  font-size: 21px;
  font-weight: 800;
  color: #0f172a;
}
.card-sub {
  margin: 5px 0 0;
  font-size: 13px;
  color: #64748b;
  line-height: 1.5;
}

.mode-tabs {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 5px;
  padding: 4px;
  border-radius: 10px;
  background: #f1f5f9;
}
.tab-btn {
  height: 36px;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: #475569;
  font-weight: 600;
  font-size: 13.5px;
  cursor: pointer;
  transition: all 0.15s ease;
}
.tab-btn.active {
  background: #ffffff;
  color: #1d4ed8;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.08);
}

.fields-stack {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.field {
  display: flex;
  flex-direction: column;
  gap: 5px;
  font-size: 13px;
  font-weight: 600;
  color: #1e293b;
}
.opt {
  font-style: normal;
  font-weight: 400;
  color: #94a3b8;
  font-size: 12px;
}
.f-input,
.pw-input,
.cap-input {
  height: 41px;
  border-radius: 9px;
}
.pw-row,
.captcha-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.pw-input,
.cap-input {
  flex: 1;
  min-width: 0;
}
.pw-toggle {
  height: 41px;
  padding: 0 12px;
  font-size: 12.5px;
  flex-shrink: 0;
}

.cap-img-btn {
  width: 132px;
  height: 41px;
  padding: 0;
  border: 1px solid #cbd5e1;
  border-radius: 9px;
  background: #f8fafc;
  overflow: hidden;
  cursor: pointer;
  display: grid;
  place-items: center;
  flex-shrink: 0;
}
.cap-img {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
}
.cap-wait {
  font-size: 11.5px;
  color: #64748b;
}
.cap-refresh-btn {
  height: 41px;
  padding: 0 10px;
  font-size: 12px;
  flex-shrink: 0;
}

.terms-check-box {
  padding: 9px 11px;
  border-radius: 10px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
}
.terms-chk-lbl {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 12px;
  line-height: 1.55;
  color: #475569;
  cursor: pointer;
}
.terms-chk {
  margin-top: 3px;
  width: 15px;
  height: 15px;
  accent-color: #2563eb;
  flex-shrink: 0;
}
.legal-lnk {
  color: #2563eb;
  font-weight: 600;
  text-decoration: none;
}
.legal-lnk:hover {
  text-decoration: underline;
}

.err-box {
  padding: 9px 12px;
  border-radius: 9px;
  background: #fef2f2;
  border: 1px solid #fecaca;
  color: #b91c1c;
  font-size: 12.5px;
  line-height: 1.45;
}

.login-btn {
  height: 44px;
  border-radius: 10px;
  font-weight: 700;
  font-size: 14.5px;
}

.legal-foot {
  font-size: 11.8px;
  color: #64748b;
  text-align: center;
  line-height: 1.6;
}

/* Legal Modal */
.legal-mask {
  position: fixed;
  inset: 0;
  z-index: 200;
  background: rgba(15, 23, 42, 0.62);
  backdrop-filter: blur(4px);
  display: grid;
  place-items: center;
  padding: 18px;
}
.legal-dialog {
  width: min(680px, 100%);
  max-height: 86vh;
  background: #ffffff;
  border-radius: 16px;
  border: 1px solid #cbd5e1;
  box-shadow: 0 26px 64px rgba(15, 23, 42, 0.3);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.legal-head {
  padding: 16px 20px;
  border-bottom: 1px solid #e2e8f0;
  background: #f8fafc;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.legal-head h3 {
  margin: 0;
  font-size: 16px;
  color: #0f172a;
}
.legal-ver {
  margin: 3px 0 0;
  font-size: 11.5px;
  color: #64748b;
}
.close-x {
  width: 32px;
  height: 32px;
  padding: 0;
  font-size: 18px;
  line-height: 1;
}

.legal-tabs {
  display: flex;
  gap: 6px;
  padding: 10px 20px 0;
  border-bottom: 1px solid #e2e8f0;
  background: #fff;
  overflow-x: auto;
}
.ltab {
  padding: 8px 12px;
  border: none;
  border-bottom: 2px solid transparent;
  background: transparent;
  font-size: 13px;
  font-weight: 600;
  color: #64748b;
  cursor: pointer;
  white-space: nowrap;
}
.ltab.on {
  color: #1d4ed8;
  border-bottom-color: #1d4ed8;
}

.legal-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 18px 22px;
  font-size: 13px;
  line-height: 1.72;
  color: #334155;
}
.legal-sec h4 {
  margin: 0 0 10px;
  font-size: 14.5px;
  color: #0f172a;
}
.legal-sec ul {
  margin: 0;
  padding-left: 18px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.legal-sec strong {
  color: #0f172a;
}

.legal-foot-bar {
  padding: 12px 20px;
  border-top: 1px solid #e2e8f0;
  background: #f8fafc;
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

@media (max-width: 960px) {
  .auth-shell {
    grid-template-columns: 1fr;
  }
  .hero-col {
    padding: 22px 18px;
  }
  .hero-headline {
    font-size: 21px;
  }
  .hero-desc,
  .hero-cards {
    display: none;
  }
  .hero-trust {
    padding-top: 4px;
    border-top: none;
  }
  .auth-col {
    padding: 18px 14px 28px;
    align-items: flex-start;
  }
  .auth-card {
    padding: 22px 18px 20px;
  }
  .cap-img-btn {
    width: 112px;
  }
}
</style>
