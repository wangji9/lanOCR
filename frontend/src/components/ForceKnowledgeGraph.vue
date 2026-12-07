<template>
  <div class="kg-card" :class="{ fullscreen: isFullscreen, tall: tall, dark: darkTheme }">
    <div class="kg-head">
      <div class="kg-title-wrap">
        <span class="kg-badge">Neo4j 知识图谱</span>
        <strong class="kg-title">{{ graph.title || '实体关系网络' }}</strong>
        <span class="kg-counts">
          {{ visibleNodes.length }} 实体 · {{ visibleEdges.length }} 关系
          <template v-if="graph.ontology_version"> · 本体 v{{ graph.ontology_version }}</template>
        </span>
      </div>

      <div class="kg-tools">
        <div class="kg-layout-switch" role="group" aria-label="图谱渲染布局切换">
          <button
            v-for="mode in LAYOUT_MODES"
            :key="mode.key"
            type="button"
            class="kg-layout-btn"
            :class="{ on: layoutMode === mode.key }"
            :title="mode.desc"
            @click="setLayoutMode(mode.key)"
          >
            {{ mode.label }}
          </button>
        </div>

        <input
          v-model.trim="searchQuery"
          type="search"
          class="kg-search"
          placeholder="定位实体/关系..."
          aria-label="筛选知识图谱实体或关系"
        />
        <select
          v-if="(graph.documents?.length || 0) > 1"
          v-model="activeDocId"
          class="kg-doc-select"
          aria-label="在全局图谱中筛选单个项目文献"
        >
          <option value="">全部项目文献 ({{ graph.documents?.length }})</option>
          <option v-for="d in graph.documents" :key="d.id" :value="d.id">
            {{ d.filename }}（{{ d.triple_count }} 关系）
          </option>
        </select>

        <label class="kg-lbl-chk" title="显示或隐藏连线上的关系词（悬停时自动高亮）">
          <input v-model="showEdgeLabels" type="checkbox" />
          <span>关系词</span>
        </label>

        <button type="button" class="kg-btn" title="放大" @click="zoomBy(1.22)">＋</button>
        <button type="button" class="kg-btn" title="缩小" @click="zoomBy(0.82)">－</button>
        <button type="button" class="kg-btn" title="适应画面居中" @click="resetView">居中</button>
        <button type="button" class="kg-btn" title="重新散开布局" @click="renderChart(true)">重排</button>
        <button
          type="button"
          class="kg-btn kg-btn-pano"
          title="生成并全屏横屏浏览高清晰全景大图"
          @click="openLandscapePhoto"
        >
          横屏全景
        </button>
        <button
          type="button"
          class="kg-btn"
          :class="{ on: darkTheme }"
          @click="darkTheme = !darkTheme"
        >
          {{ darkTheme ? '浅色' : '星图' }}
        </button>
        <button type="button" class="kg-btn" title="导出高清 PNG" @click="exportPng">导图</button>
        <button type="button" class="kg-btn" @click="toggleFullscreen">
          {{ isFullscreen ? '还原' : '全屏' }}
        </button>
      </div>
    </div>

    <!-- Interactive Ontology Category Legend Filter -->
    <div class="kg-legend">
      <button
        type="button"
        class="kg-legend-pill"
        :class="{ active: activeCategory === '' }"
        @click="activeCategory = ''"
      >
        全部类目 ({{ visibleNodes.length }})
      </button>
      <button
        v-for="cat in categories"
        :key="cat.name"
        type="button"
        class="kg-legend-pill"
        :class="{ active: activeCategory === cat.name }"
        @click="activeCategory = activeCategory === cat.name ? '' : cat.name"
      >
        <span class="kg-dot" :style="{ background: catColor(cat.name) }" />
        <span>{{ cat.name }} ({{ cat.count }})</span>
      </button>
    </div>

    <!-- Full-Width Interactive Canvas (Wheel strictly zooms, Mouse drags smoothly) -->
    <div class="kg-canvas-wrap" @wheel.prevent>
      <div ref="chartElRef" class="kg-echarts-canvas" />

      <!-- Floating Node / Triple Inspector -->
      <div v-if="selectedNode || selectedEdge" class="kg-inspector">
        <template v-if="selectedEdge">
          <div class="kg-ins-top">
            <span class="kg-ins-rel-tag">{{ selectedEdge.relation }}</span>
            <strong>{{ nodeLabel(selectedEdge.source) }}</strong>
            <span>→</span>
            <strong>{{ nodeLabel(selectedEdge.target) }}</strong>
            <button type="button" class="kg-ins-close" @click="clearSelection">×</button>
          </div>
          <div v-if="selectedEdge.desc" class="kg-ins-desc">{{ selectedEdge.desc }}</div>
          <div v-if="selectedEdge.evidences?.length" class="kg-evs">
            <div v-for="(ev, idx) in selectedEdge.evidences" :key="idx" class="kg-ev-row">
              <span class="kg-ev-doc">《{{ ev.filename }}》 p.{{ ev.page_number }}：{{ ev.excerpt }}</span>
              <button type="button" class="kg-jump-btn" @click="emitJump(ev)">定位原文 ↗</button>
            </div>
          </div>
          <button type="button" class="kg-ask-btn" @click="askEdgeInAgent(selectedEdge)">
            ✦ 智能体深度追问此三元组关系 (GraphRAG)
          </button>
        </template>

        <template v-else-if="selectedNode">
          <div class="kg-ins-top">
            <span class="kg-dot" :style="{ background: catColor(selectedNode.category) }" />
            <strong>{{ selectedNode.label }}</strong>
            <span class="kg-ins-cat">{{ selectedNode.category }}</span>
            <span v-if="selectedNode.doc_count" class="kg-ins-docs">涉及 {{ selectedNode.doc_count }} 篇文献</span>
            <button type="button" class="kg-ins-close" @click="clearSelection">×</button>
          </div>
          <div v-if="selectedNode.desc" class="kg-ins-desc">{{ selectedNode.desc }}</div>
          <div v-if="selectedRelations.length" class="kg-ins-rels">
            <button
              v-for="(rel, i) in selectedRelations"
              :key="i"
              type="button"
              class="kg-rel-chip"
              @click="selectEdgeByObj(rel.edge)"
            >
              {{ rel.text }}
            </button>
          </div>
          <div v-if="selectedNode.evidences?.length" class="kg-evs">
            <div v-for="(ev, idx) in selectedNode.evidences" :key="idx" class="kg-ev-row">
              <span class="kg-ev-doc">《{{ ev.filename }}》 p.{{ ev.page_number }}：{{ ev.excerpt }}</span>
              <button type="button" class="kg-jump-btn" @click="emitJump(ev)">定位原文 ↗</button>
            </div>
          </div>
          <button type="button" class="kg-ask-btn" @click="askNodeInAgent(selectedNode)">
            ✦ 基于实体「{{ selectedNode.label }}」启用 GraphRAG 追问
          </button>
        </template>
      </div>
    </div>

    <!-- Global High-Res Landscape Panorama Photo Viewer (Rotates 90° on Portrait Mobile) -->
    <div v-if="panoOpen" class="kg-pano-mask" @click.self="closeLandscapePhoto">
      <div class="kg-pano-stage" :class="{ rotated: panoRotated }">
        <div class="kg-pano-bar">
          <strong class="kg-pano-title">
            {{ graph.title || '全球本体知识图谱' }}（横屏全景图 · {{ visibleNodes.length }} 实体）
          </strong>
          <div class="kg-pano-acts">
            <button type="button" class="kg-btn" @click="zoomPano(1.25)">＋</button>
            <button type="button" class="kg-btn" @click="zoomPano(0.8)">－</button>
            <button type="button" class="kg-btn" @click="resetPanoTransform">适应</button>
            <button type="button" class="kg-btn kg-btn-pano" @click="downloadPanoPhoto">保存大图</button>
            <button type="button" class="kg-btn" @click="closeLandscapePhoto">关闭 ✕</button>
          </div>
        </div>
        <div
          class="kg-pano-viewport"
          @touchstart.stop="onPanoTouchStart"
          @touchmove.prevent.stop="onPanoTouchMove"
          @touchend="onPanoTouchEnd"
          @wheel.prevent="onPanoWheel"
          @dblclick="togglePanoDoubleTap"
        >
          <img
            v-if="panoUrl"
            :src="panoUrl"
            alt="知识图谱横屏全景图"
            class="kg-pano-img"
            :style="{
              transform: `translate(${panoTx}px, ${panoTy}px) scale(${panoScale})`,
            }"
            draggable="false"
          />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts/core'
import { GraphChart } from 'echarts/charts'
import { TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import type { KgEdge, KgEvidenceItem, KgNode, KnowledgeGraphData, LibraryOntology } from '@/types/ocr'

echarts.use([GraphChart, TooltipComponent, CanvasRenderer])

type LayoutMode = 'force' | 'circular' | 'concentric' | 'ontology_lanes'

const LAYOUT_MODES: Array<{ key: LayoutMode; label: string; desc: string }> = [
  { key: 'force', label: '力导向', desc: '全宽自适应 Neo4j 力导向网络，分散清晰、指向明确' },
  { key: 'circular', label: '椭圆和弦', desc: '全宽椭圆环带排布，零重叠展示跨文献关联' },
  { key: 'concentric', label: '同心辐射', desc: '全宽同心椭圆分层辐射，突出核心枢纽节点' },
  { key: 'ontology_lanes', label: '本体聚类', desc: '按本体类目比例分块平铺，占满画幅无遮挡' },
]

const props = withDefaults(
  defineProps<{
    graph: KnowledgeGraphData
    ontology?: LibraryOntology | null
    tall?: boolean
  }>(),
  { ontology: null, tall: false }
)

const emit = defineEmits<{
  (e: 'jump', payload: { document_id: string; page_index: number; block_id: string }): void
  (e: 'ask-agent', prompt: string): void
}>()

// Vibrant Neo4j-inspired crisp sphere colors
const NEO4J_PALETTE: Record<string, string> = {
  原典作品: '#4C8EDA',
  核心人物: '#F79767',
  译者与学者: '#6366F1',
  出版译本与刊物: '#0EA5E9',
  故事母题: '#A855F7',
  文化意象与器物: '#EC4899',
  地理空间: '#2BB673',
  历史时期: '#EAB308',
  机构与社团: '#14B8A6',
  跨文化事件: '#F16667',
  超自然现象: '#C084FC',
  译介路径: '#06B6D4',
  民间信仰体系: '#FB7185',
  文献: '#4C8EDA',
  概念: '#A855F7',
  自然现象: '#2BB673',
  人物: '#F79767',
  事件: '#F16667',
  地域: '#06B6D4',
}
const HASH_COLORS = ['#4C8EDA', '#F79767', '#A855F7', '#2BB673', '#0EA5E9', '#EC4899', '#14B8A6', '#F16667']

const chartElRef = ref<HTMLElement | null>(null)
const layoutMode = ref<LayoutMode>('force')
const darkTheme = ref(false)
const activeCategory = ref('')
const activeDocId = ref('')
const searchQuery = ref('')
const showEdgeLabels = ref((props.graph.nodes?.length || 0) <= 28)
const isFullscreen = ref(false)
const selectedNode = ref<KgNode | null>(null)
const selectedEdge = ref<KgEdge | null>(null)

let chartInstance: echarts.ECharts | null = null
let resizeObs: ResizeObserver | null = null
let cachedCoords = new Map<string, { x: number; y: number }>()
let lastLayoutSig = ''
let animTimer: number | null = null

const visibleNodes = computed(() => {
  const docF = activeDocId.value
  const nodes = props.graph.nodes || []
  if (!docF) return nodes
  const matchedIds = new Set(nodes.filter((n) => (n.document_ids || []).includes(docF)).map((n) => n.id))
  for (const e of props.graph.edges || []) {
    if ((e.document_ids || []).includes(docF)) {
      matchedIds.add(e.source)
      matchedIds.add(e.target)
    }
  }
  return nodes.filter((n) => matchedIds.has(n.id))
})

// Enforce strictly AT MOST ONE edge between any unordered pair {a, b}
const visibleEdges = computed(() => {
  const validIds = new Set(visibleNodes.value.map((n) => n.id))
  const docF = activeDocId.value
  const pairSeen = new Set<string>()
  const out: KgEdge[] = []
  const rawList = [...(props.graph.edges || [])].sort(
    (a, b) => (b.doc_count || 1) - (a.doc_count || 1) || (b.weight || 1) - (a.weight || 1)
  )
  for (const e of rawList) {
    if (!validIds.has(e.source) || !validIds.has(e.target) || e.source === e.target) continue
    if (docF && e.document_ids?.length && !e.document_ids.includes(docF)) continue
    const pairKey = e.source < e.target ? `${e.source}::${e.target}` : `${e.target}::${e.source}`
    if (pairSeen.has(pairKey)) continue
    pairSeen.add(pairKey)
    out.push(e)
  }
  return out
})

const nodeMap = computed(() => {
  const m = new Map<string, KgNode>()
  for (const n of visibleNodes.value) m.set(n.id, n)
  return m
})

const categories = computed(() => {
  const counts = new Map<string, number>()
  for (const n of visibleNodes.value) {
    const c = n.category || '故事母题'
    counts.set(c, (counts.get(c) || 0) + 1)
  }
  return Array.from(counts.entries())
    .sort((a, b) => b[1] - a[1])
    .map(([name, count]) => ({ name, count }))
})

const selectedRelations = computed(() => {
  if (!selectedNode.value) return []
  const id = selectedNode.value.id
  return visibleEdges.value
    .filter((e) => e.source === id || e.target === id)
    .slice(0, 12)
    .map((e) => ({
      edge: e,
      text: `${nodeLabel(e.source)} —[${e.relation}]→ ${nodeLabel(e.target)}`,
    }))
})

function nodeLabel(id: string): string {
  return nodeMap.value.get(id)?.label || id
}

function catColor(cat: string): string {
  const custom = props.ontology?.entity_types?.find((t) => t.name === cat)?.color
  if (custom && custom !== '#4f46e5') return custom
  if (NEO4J_PALETTE[cat]) return NEO4J_PALETTE[cat]
  let h = 0
  for (let i = 0; i < cat.length; i++) h = (h * 31 + cat.charCodeAt(i)) >>> 0
  return HASH_COLORS[h % HASH_COLORS.length]
}

function escHtml(raw: string): string {
  return (raw || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function hexToRgba(hex: string, alpha: number): string {
  const clean = hex.replace('#', '')
  if (clean.length !== 6) return `rgba(76,142,218,${alpha})`
  const r = parseInt(clean.slice(0, 2), 16)
  const g = parseInt(clean.slice(2, 4), 16)
  const b = parseInt(clean.slice(4, 6), 16)
  return `rgba(${r},${g},${b},${alpha})`
}

function matchesSearch(n: KgNode): boolean {
  const q = searchQuery.value.toLowerCase()
  if (!q) return true
  return (
    (n.label || '').toLowerCase().includes(q) ||
    (n.category || '').toLowerCase().includes(q) ||
    (n.desc || '').toLowerCase().includes(q) ||
    (n.aliases || []).some((a) => a.toLowerCase().includes(q))
  )
}

/**
 * Compute spacious full-width landscape coordinates matched to the real container aspect ratio
 * so the graph fills both left & right width evenly with zero node/label collisions.
 */
function computeLayoutCoords(
  nodes: KgNode[],
  edges: KgEdge[],
  mode: LayoutMode,
  forceW?: number,
  forceH?: number
): Map<string, { x: number; y: number }> {
  const out = new Map<string, { x: number; y: number }>()
  if (!nodes.length) return out

  const rectW = forceW ?? Math.max(760, chartElRef.value?.clientWidth || 1400)
  const rectH = forceH ?? Math.max(460, chartElRef.value?.clientHeight || 720)
  const W = rectW
  const H = rectH

  const degMap = new Map<string, number>()
  for (const e of edges) {
    degMap.set(e.source, (degMap.get(e.source) || 0) + 1)
    degMap.set(e.target, (degMap.get(e.target) || 0) + 1)
  }

  const catOrder = new Map(categories.value.map((c, idx) => [c.name, idx]))
  const sortedNodes = [...nodes].sort((a, b) => {
    const ca = catOrder.get(a.category || '故事母题') ?? 99
    const cb = catOrder.get(b.category || '故事母题') ?? 99
    if (ca !== cb) return ca - cb
    return (degMap.get(b.id) || 0) - (degMap.get(a.id) || 0)
  })

  if (mode === 'circular') {
    // Full-width dual-ellipse chord layout: inner ring for major hubs, outer wide ellipse for remaining nodes
    const outerNodes = sortedNodes.length > 52 ? sortedNodes.slice(0, Math.ceil(sortedNodes.length * 0.65)) : sortedNodes
    const innerNodes = sortedNodes.length > 52 ? sortedNodes.slice(outerNodes.length) : []

    outerNodes.forEach((n, idx) => {
      const ang = (idx / outerNodes.length) * Math.PI * 2 - Math.PI / 2
      out.set(n.id, {
        x: W / 2 + Math.cos(ang) * (W * 0.45),
        y: H / 2 + Math.sin(ang) * (H * 0.42),
      })
    })
    innerNodes.forEach((n, idx) => {
      const ang = (idx / innerNodes.length) * Math.PI * 2
      out.set(n.id, {
        x: W / 2 + Math.cos(ang) * (W * 0.25),
        y: H / 2 + Math.sin(ang) * (H * 0.24),
      })
    })
    return out
  }

  if (mode === 'concentric') {
    const byHub = [...nodes].sort((a, b) => {
      const sa = (degMap.get(a.id) || 0) * 2 + (a.doc_count || 1) * 3 + (a.weight || 1)
      const sb = (degMap.get(b.id) || 0) * 2 + (b.doc_count || 1) * 3 + (b.weight || 1)
      return sb - sa
    })
    const rings: KgNode[][] = [[], [], [], []]
    byHub.forEach((n, idx) => {
      if (idx < 3) rings[0].push(n)
      else if (idx < 14) rings[1].push(n)
      else if (idx < 42) rings[2].push(n)
      else rings[3].push(n)
    })
    const factors = [0.1, 0.23, 0.35, 0.46]
    rings.forEach((rNodes, rIdx) => {
      const m = rNodes.length
      if (!m) return
      const fx = m === 1 && rIdx === 0 ? 0 : factors[rIdx] * W
      const fy = m === 1 && rIdx === 0 ? 0 : factors[rIdx] * H
      rNodes.forEach((nd, i) => {
        const ang = (i / m) * Math.PI * 2 + rIdx * 0.38
        out.set(nd.id, {
          x: W / 2 + Math.cos(ang) * fx,
          y: H / 2 + Math.sin(ang) * fy,
        })
      })
    })
    return out
  }

  if (mode === 'ontology_lanes') {
    // Proportional horizontal shelves across full landscape width (no tall vertical pill stacks!)
    const groups = new Map<string, KgNode[]>()
    for (const n of sortedNodes) {
      const c = n.category || '故事母题'
      const arr = groups.get(c) || []
      arr.push(n)
      groups.set(c, arr)
    }
    const keys = Array.from(groups.keys())
    // Allocate 2 horizontal rows of category zones across full width
    const rowCount = keys.length > 5 ? 2 : 1
    const perRow = Math.ceil(keys.length / rowCount)
    const rowGap = 36
    const usableH = H - (rowCount - 1) * rowGap
    const rowH = usableH / rowCount

    for (let r = 0; r < rowCount; r++) {
      const rowKeys = keys.slice(r * perRow, (r + 1) * perRow)
      const totalItemsInRow = rowKeys.reduce((acc, k) => acc + Math.max(2, (groups.get(k) || []).length), 0)
      let cursorX = 0
      const boxY = r * (rowH + rowGap)

      rowKeys.forEach((ck) => {
        const items = groups.get(ck) || []
        const weightShare = Math.max(2, items.length) / Math.max(1, totalItemsInRow)
        const boxW = Math.max(120, weightShare * W - 20)
        const cols = Math.max(1, Math.min(items.length, Math.round(Math.sqrt(items.length * (boxW / Math.max(1, rowH)) * 1.15))))
        const rows = Math.max(1, Math.ceil(items.length / cols))
        const cellW = boxW / cols
        const cellH = rowH / rows

        items.forEach((nd, iIdx) => {
          const cx = iIdx % cols
          const cy = Math.floor(iIdx / cols)
          const stagger = cy % 2 === 1 && cols > 1 ? cellW * 0.14 : 0
          out.set(nd.id, {
            x: cursorX + (cx + 0.5) * cellW + stagger,
            y: boxY + (cy + 0.5) * cellH,
          })
        })
        cursorX += weightShare * W
      })
    }
    return out
  }

  // Default: 'force' — Anisotropic Widescreen Force-Directed Solver matching exact Neo4j dispersion & bounding box!
  const nCnt = sortedNodes.length
  const sim = sortedNodes.map((nd, idx) => {
    const theta = idx * 2.39996323
    const radRatio = Math.sqrt((idx + 0.5) / Math.max(1, nCnt))
    const deg = degMap.get(nd.id) || 1
    const sz = Math.round(Math.min(46, Math.max(24, 18 + Math.sqrt(Math.max(1, Number(nd.weight) || 2) + deg * 0.9) * 4.5)))
    return {
      id: nd.id,
      r: sz / 2,
      x: W / 2 + Math.cos(theta) * radRatio * (W * 0.44),
      y: H / 2 + Math.sin(theta) * radRatio * (H * 0.42),
      vx: 0,
      vy: 0,
    }
  })

  const simById = new Map(sim.map((s) => [s.id, s]))
  const padX = 52
  const padY = 42
  const repulseStrength = Math.max(2400, 1400 + nCnt * 36)
  const iterations = 210

  for (let iter = 0; iter < iterations; iter++) {
    const cooling = Math.max(0.12, 1 - iter / iterations)

    // 1. Pairwise anisotropic repulsion + horizontal label-clearance separation
    for (let i = 0; i < nCnt; i++) {
      const a = sim[i]
      for (let j = i + 1; j < nCnt; j++) {
        const b = sim[j]
        let dx = b.x - a.x
        let dy = b.y - a.y
        // Scale dy weakly during distance check so clusters naturally elongate horizontally across the wide canvas!
        const scaledDistSq = dx * dx * 0.65 + dy * dy * 1.45 + 64
        const dist = Math.max(1, Math.sqrt(dx * dx + dy * dy))
        const ux = dx / dist
        const uy = dy / dist

        const rep = (repulseStrength / scaledDistSq) * cooling
        a.vx -= ux * rep * 1.25
        a.vy -= uy * rep * 0.85
        b.vx += ux * rep * 1.25
        b.vy += uy * rep * 0.85

        // Strict non-overlapping circle + bottom-label clearance
        const reqX = a.r + b.r + 74
        const reqY = a.r + b.r + 56
        if (Math.abs(dx) < reqX && Math.abs(dy) < reqY) {
          const pushX = ((reqX - Math.abs(dx)) * 0.22) * (dx >= 0 ? -1 : 1)
          const pushY = ((reqY - Math.abs(dy)) * 0.22) * (dy >= 0 ? -1 : 1)
          a.x += pushX
          a.y += pushY
          b.x -= pushX
          b.y -= pushY
        }
      }
    }

    // 2. Edge springs
    for (const e of edges) {
      const s = simById.get(e.source)
      const t = simById.get(e.target)
      if (!s || !t) continue
      const dx = t.x - s.x
      const dy = t.y - s.y
      const dist = Math.max(1, Math.hypot(dx, dy))
      const rest = Math.max(88, Math.min(165, 118 + (s.r + t.r) * 0.7))
      const f = (dist - rest) * 0.045 * Math.max(0.3, cooling)
      const fx = (dx / dist) * f
      const fy = (dy / dist) * f
      s.vx += fx
      s.vy += fy
      t.vx -= fx
      t.vy -= fy
    }

    // 3. Landscape gravity (gentler on X so sides fill out cleanly, firmer on Y) + clamping inside viewport!
    for (const nd of sim) {
      nd.vx += (W / 2 - nd.x) * 0.008
      nd.vy += (H / 2 - nd.y) * 0.022
      nd.vx *= 0.76
      nd.vy *= 0.76
      nd.x = Math.max(padX, Math.min(W - padX, nd.x + nd.vx))
      nd.y = Math.max(padY, Math.min(H - padY - 14, nd.y + nd.vy))
    }
  }

  for (const s of sim) {
    out.set(s.id, { x: Number(s.x.toFixed(1)), y: Number(s.y.toFixed(1)) })
  }
  return out
}

function buildOption(recomputeLayout = false, forceW?: number, forceH?: number) {
  const nodes = visibleNodes.value
  const edges = visibleEdges.value
  const nCnt = nodes.length

  const curSig = `${layoutMode.value}:${activeDocId.value}:${nodes.map((n) => n.id).join(',')}:${edges.length}`
  const customCoords =
    forceW && forceH
      ? computeLayoutCoords(nodes, edges, layoutMode.value, forceW, forceH)
      : null
  if (!customCoords && (recomputeLayout || curSig !== lastLayoutSig || !cachedCoords.size)) {
    cachedCoords = computeLayoutCoords(nodes, edges, layoutMode.value)
    lastLayoutSig = curSig
  }
  const activeCoords = customCoords || cachedCoords

  const degMap = new Map<string, number>()
  for (const e of edges) {
    degMap.set(e.source, (degMap.get(e.source) || 0) + 1)
    degMap.set(e.target, (degMap.get(e.target) || 0) + 1)
  }

  // Uniform high-contrast black text (white only if user turns on dark starfield mode)
  const labelFg = darkTheme.value ? '#f1f5f9' : '#0f172a'
  const labelBg = darkTheme.value ? 'rgba(15,23,42,0.88)' : 'rgba(255,255,255,0.92)'
  const edgeLblFg = darkTheme.value ? '#f8fafc' : '#0f172a'
  const edgeLblBg = darkTheme.value ? 'rgba(15,23,42,0.94)' : '#ffffff'
  const edgeLblBorder = darkTheme.value ? '#64748b' : '#64748b'

  const seriesCategories = categories.value.map((c) => ({
    name: c.name,
    itemStyle: { color: catColor(c.name) },
  }))
  const catIndexMap = new Map(seriesCategories.map((c, idx) => [c.name, idx]))

  const qActive = Boolean(searchQuery.value)
  const matchedNodeIds = new Set<string>()
  if (qActive) {
    for (const n of nodes) {
      if (matchesSearch(n)) matchedNodeIds.add(n.id)
    }
  }

  const eNodes = nodes.map((nd) => {
    const deg = degMap.get(nd.id) || 1
    const rawMetric = Math.max(1, Number(nd.weight) || 2) + deg * 0.85 + Math.max(0, (nd.doc_count || 1) - 1) * 1.4
    // Clean Neo4j sphere size scaled moderately so labels sit cleanly below without circle-text overflow
    const symbolSize = Math.round(Math.min(46, Math.max(22, 16 + Math.sqrt(rawMetric) * 4.5)))
    const baseColor = catColor(nd.category || '故事母题')
    const isSel = selectedNode.value?.id === nd.id
    const catDimmed = Boolean(activeCategory.value && (nd.category || '故事母题') !== activeCategory.value)
    const searchDimmed =
      qActive &&
      !matchedNodeIds.has(nd.id) &&
      !edges.some(
        (e) =>
          (e.source === nd.id && matchedNodeIds.has(e.target)) ||
          (e.target === nd.id && matchedNodeIds.has(e.source))
      )
    const opacity = catDimmed || searchDimmed ? 0.15 : 1
    const pos = activeCoords.get(nd.id) || { x: 400, y: 300 }

    return {
      id: nd.id,
      name: nd.label,
      value: nd.doc_count || 1,
      category: catIndexMap.get(nd.category || '故事母题') ?? 0,
      symbolSize,
      x: pos.x,
      y: pos.y,
      draggable: true,
      itemStyle: {
        color: baseColor,
        borderColor: isSel ? (darkTheme.value ? '#fef08a' : '#0f172a') : '#ffffff',
        borderWidth: isSel ? 3.8 : 2.4,
        shadowBlur: isSel ? 16 : 6,
        shadowColor: hexToRgba(baseColor, isSel ? 0.65 : 0.3),
        opacity,
      },
      // UNIFORM BLACK TEXT cleanly outside bottom of sphere — NEVER inside, NEVER mixed colors
      label: {
        show: nCnt <= 130 || opacity === 1,
        position: 'bottom',
        distance: 4,
        color: labelFg,
        backgroundColor: labelBg,
        borderRadius: 3,
        padding: [1, 4],
        fontSize: symbolSize >= 36 ? 12 : 11,
        fontWeight: symbolSize >= 32 || isSel ? 600 : 500,
        formatter: () => (nd.label.length > 14 ? `${nd.label.slice(0, 13)}…` : nd.label),
      },
      rawNode: nd,
    }
  })

  const eLinks = edges.map((ed) => {
    const srcNode = nodeMap.value.get(ed.source)
    const tgtNode = nodeMap.value.get(ed.target)
    const isSelEdge =
      selectedEdge.value &&
      selectedEdge.value.source === ed.source &&
      selectedEdge.value.target === ed.target
    const catMatch =
      !activeCategory.value ||
      (srcNode?.category || '故事母题') === activeCategory.value ||
      (tgtNode?.category || '故事母题') === activeCategory.value
    const searchMatch =
      !qActive ||
      matchedNodeIds.has(ed.source) ||
      matchedNodeIds.has(ed.target) ||
      (ed.relation || '').toLowerCase().includes(searchQuery.value.toLowerCase())
    const lineOpacity = isSelEdge ? 1 : catMatch && searchMatch ? (darkTheme.value ? 0.78 : 0.82) : 0.1
    const strokeClr = isSelEdge ? '#2563eb' : darkTheme.value ? '#94a3b8' : '#475569'

    return {
      source: ed.source,
      target: ed.target,
      value: ed.relation,
      rawEdge: ed,
      lineStyle: {
        color: strokeClr,
        width: isSelEdge ? 3.2 : Math.min(2.8, 1.6 + Math.max(0, (ed.weight || 1) - 1) * 0.35),
        curveness: layoutMode.value === 'circular' ? 0.22 : 0.08,
        opacity: lineOpacity,
      },
      label: {
        show: Boolean(showEdgeLabels.value || isSelEdge),
        formatter: ed.relation,
        fontSize: 10.5,
        fontWeight: 600,
        color: isSelEdge ? '#1d4ed8' : edgeLblFg,
        backgroundColor: edgeLblBg,
        borderColor: isSelEdge ? '#2563eb' : edgeLblBorder,
        borderWidth: 1,
        borderRadius: 4,
        padding: [2, 6],
      },
    }
  })

  return {
    backgroundColor: darkTheme.value ? '#0f172a' : '#f8fafc',
    animationDurationUpdate: 680,
    animationEasingUpdate: 'cubicOut',
    tooltip: {
      trigger: 'item',
      confine: true,
      backgroundColor: darkTheme.value ? 'rgba(15,23,42,0.96)' : 'rgba(255,255,255,0.98)',
      borderColor: darkTheme.value ? '#475569' : '#94a3b8',
      textStyle: {
        color: darkTheme.value ? '#f8fafc' : '#0f172a',
        fontSize: 12,
      },
      formatter: (params: any) => {
        if (params.dataType === 'node') {
          const nd: KgNode | undefined = params.data?.rawNode
          if (!nd) return ''
          const deg = degMap.get(nd.id) || 0
          return (
            `<div style="max-width:260px;white-space:normal;line-height:1.5">` +
            `<div style="font-weight:700;margin-bottom:3px">${escHtml(nd.label)} ` +
            `<span style="font-size:11px;color:${catColor(nd.category)}">[${escHtml(nd.category)}]</span></div>` +
            `<div style="font-size:11px;opacity:0.8">关联关系 ${deg} 条 · 涉及 ${nd.doc_count || 1} 篇文献</div>` +
            (nd.desc ? `<div style="margin-top:4px;font-size:11.5px">${escHtml(nd.desc)}</div>` : '') +
            `</div>`
          )
        }
        if (params.dataType === 'edge') {
          const ed: KgEdge | undefined = params.data?.rawEdge
          if (!ed) return ''
          return (
            `<div style="max-width:270px;white-space:normal;line-height:1.5">` +
            `<div style="font-weight:700">${escHtml(nodeLabel(ed.source))} —[${escHtml(ed.relation)}]→ ${escHtml(nodeLabel(ed.target))}</div>` +
            (ed.desc ? `<div style="margin-top:4px;font-size:11.5px;opacity:0.9">${escHtml(ed.desc)}</div>` : '') +
            `</div>`
          )
        }
        return ''
      },
    },
    series: [
      {
        type: 'graph',
        layout: 'none',
        left: 26,
        right: 26,
        top: 24,
        bottom: 34,
        roam: true,
        scaleLimit: { min: 0.25, max: 4.5 },
        data: eNodes,
        links: eLinks,
        categories: seriesCategories,
        edgeSymbol: ['none', 'arrow'],
        edgeSymbolSize: [0, 10],
        labelLayout: {
          hideOverlap: true,
        },
        emphasis: {
          focus: 'adjacency',
          scale: 1.18,
          lineStyle: {
            width: 3.6,
            opacity: 1,
          },
          edgeLabel: {
            show: true,
            fontSize: 11.5,
            fontWeight: 'bold',
            color: '#0f172a',
            backgroundColor: '#ffffff',
            borderColor: '#2563eb',
            borderWidth: 1,
            borderRadius: 4,
            padding: [2, 6],
          },
        },
      },
    ],
  }
}

function renderChart(recomputeLayout = false) {
  if (!chartInstance) return
  chartInstance.setOption(buildOption(recomputeLayout) as any, { notMerge: true })
}

function zoomBy(factor: number) {
  if (!chartInstance) return
  const opt = chartInstance.getOption() as any
  const curZoom = opt?.series?.[0]?.zoom ?? 1
  const nextZoom = Math.max(0.25, Math.min(4.5, Number((curZoom * factor).toFixed(2))))
  chartInstance.setOption({ series: [{ zoom: nextZoom }] })
}

function resetView() {
  renderChart(true)
}

function initChart() {
  if (!chartElRef.value) return
  if (!chartInstance) {
    chartInstance = echarts.init(chartElRef.value, undefined, { renderer: 'canvas' })
    chartInstance.on('click', (params: any) => {
      if (params.dataType === 'node' && params.data?.rawNode) {
        selectedEdge.value = null
        selectedNode.value = params.data.rawNode
        renderChart(false)
      } else if (params.dataType === 'edge' && params.data?.rawEdge) {
        selectedNode.value = null
        selectedEdge.value = params.data.rawEdge
        renderChart(false)
      }
    })
  }
  renderChart(true)

  if (!resizeObs && typeof ResizeObserver !== 'undefined') {
    resizeObs = new ResizeObserver(() => {
      if (animTimer !== null) window.clearTimeout(animTimer)
      animTimer = window.setTimeout(() => {
        chartInstance?.resize()
        renderChart(true)
      }, 120)
    })
    resizeObs.observe(chartElRef.value)
  }
}

function setLayoutMode(mode: LayoutMode) {
  if (layoutMode.value === mode) return
  layoutMode.value = mode
  renderChart(true)
}

function clearSelection() {
  selectedNode.value = null
  selectedEdge.value = null
  renderChart(false)
}

function selectEdgeByObj(edge: KgEdge) {
  selectedNode.value = null
  selectedEdge.value = edge
  renderChart(false)
}

function emitJump(ev: KgEvidenceItem) {
  if (!ev.document_id) return
  emit('jump', {
    document_id: ev.document_id,
    page_index: ev.page_index ?? Math.max(0, (ev.page_number || 1) - 1),
    block_id: ev.block_id || '',
  })
}

function askNodeInAgent(n: KgNode) {
  emit(
    'ask-agent',
    `请启用 GraphRAG 结合本体知识图谱与馆藏文献原文，深入梳理实体「${n.label}」（${n.category}）的多文献关联网络、关键事件与文化研究意义。`
  )
}

function askEdgeInAgent(e: KgEdge) {
  const sn = nodeLabel(e.source)
  const tn = nodeLabel(e.target)
  emit(
    'ask-agent',
    `请启用 GraphRAG 结合知识图谱三元组「${sn} —[${e.relation}]→ ${tn}」及关联文献依据，详细考证二者之间的历史/文本脉络与多跳延伸关系。`
  )
}

function exportPng() {
  if (!chartInstance) return
  const dataUrl = chartInstance.getDataURL({
    type: 'png',
    pixelRatio: 2,
    backgroundColor: darkTheme.value ? '#0f172a' : '#ffffff',
  })
  const a = document.createElement('a')
  a.href = dataUrl
  a.download = `${(props.graph.title || 'knowledge-graph').replace(/[\\/:*?"<>|]/g, '_')}.png`
  a.click()
}

async function toggleFullscreen() {
  isFullscreen.value = !isFullscreen.value
  await nextTick()
  window.setTimeout(() => {
    chartInstance?.resize()
    renderChart(true)
  }, 80)
}

// ---------- Global High-Resolution Landscape Panorama Viewer ----------
const panoOpen = ref(false)
const panoUrl = ref('')
const panoRotated = ref(false)
const panoScale = ref(1)
const panoTx = ref(0)
const panoTy = ref(0)
let panoPinchStartDist = 0
let panoPinchStartScale = 1
let panoDragLastX = 0
let panoDragLastY = 0
let panoDragging = false

function updatePanoOrientation() {
  panoRotated.value = window.innerHeight > window.innerWidth && window.innerWidth <= 900
}

function resetPanoTransform() {
  panoScale.value = 1
  panoTx.value = 0
  panoTy.value = 0
}

function zoomPano(factor: number) {
  panoScale.value = Math.max(0.75, Math.min(4.5, Number((panoScale.value * factor).toFixed(2))))
}

function togglePanoDoubleTap() {
  if (panoScale.value > 1.2) {
    resetPanoTransform()
  } else {
    panoScale.value = 2.1
  }
}

function openLandscapePhoto() {
  const host = document.createElement('div')
  host.style.cssText = 'position:fixed;left:-9999px;top:-9999px;width:1560px;height:880px;pointer-events:none;'
  document.body.appendChild(host)
  const tmpChart = echarts.init(host, undefined, { renderer: 'canvas', width: 1560, height: 880 })
  try {
    const opt = buildOption(true, 1560, 880) as any
    opt.animation = false
    opt.animationDurationUpdate = 0
    tmpChart.setOption(opt, { notMerge: true })
    panoUrl.value = tmpChart.getDataURL({
      type: 'png',
      pixelRatio: 2,
      backgroundColor: darkTheme.value ? '#0f172a' : '#f8fafc',
    })
    updatePanoOrientation()
    resetPanoTransform()
    panoOpen.value = true
  } finally {
    tmpChart.dispose()
    host.remove()
  }
}

function closeLandscapePhoto() {
  panoOpen.value = false
}

function downloadPanoPhoto() {
  if (!panoUrl.value) return
  const a = document.createElement('a')
  a.href = panoUrl.value
  a.download = `${(props.graph.title || 'knowledge-graph-landscape').replace(/[\\/:*?"<>|]/g, '_')}.png`
  a.click()
}

function onPanoWheel(ev: WheelEvent) {
  zoomPano(ev.deltaY < 0 ? 1.16 : 0.86)
}

function onPanoTouchStart(ev: TouchEvent) {
  if (ev.touches.length === 1) {
    panoDragging = true
    panoDragLastX = ev.touches[0].clientX
    panoDragLastY = ev.touches[0].clientY
  } else if (ev.touches.length === 2) {
    panoDragging = false
    panoPinchStartDist = Math.hypot(
      ev.touches[0].clientX - ev.touches[1].clientX,
      ev.touches[0].clientY - ev.touches[1].clientY
    )
    panoPinchStartScale = panoScale.value
  }
}

function onPanoTouchMove(ev: TouchEvent) {
  if (ev.touches.length === 1 && panoDragging) {
    const dx = ev.touches[0].clientX - panoDragLastX
    const dy = ev.touches[0].clientY - panoDragLastY
    panoDragLastX = ev.touches[0].clientX
    panoDragLastY = ev.touches[0].clientY
    // Compensate 90deg clockwise rotation when viewport is portrait mobile
    if (panoRotated.value) {
      panoTx.value += dy
      panoTy.value -= dx
    } else {
      panoTx.value += dx
      panoTy.value += dy
    }
  } else if (ev.touches.length === 2 && panoPinchStartDist > 0) {
    const dist = Math.hypot(
      ev.touches[0].clientX - ev.touches[1].clientX,
      ev.touches[0].clientY - ev.touches[1].clientY
    )
    panoScale.value = Math.max(
      0.75,
      Math.min(4.5, Number((panoPinchStartScale * (dist / panoPinchStartDist)).toFixed(2)))
    )
  }
}

function onPanoTouchEnd(ev: TouchEvent) {
  if (ev.touches.length < 2) panoPinchStartDist = 0
  if (ev.touches.length === 0) panoDragging = false
}

watch(
  () => props.graph,
  () => {
    selectedNode.value = null
    selectedEdge.value = null
    showEdgeLabels.value = (props.graph.nodes?.length || 0) <= 28
    renderChart(true)
  },
  { deep: true }
)

watch([activeCategory, searchQuery, showEdgeLabels, darkTheme, activeDocId], () => {
  renderChart(false)
})

onMounted(async () => {
  await nextTick()
  initChart()
  window.addEventListener('resize', updatePanoOrientation)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', updatePanoOrientation)
  if (animTimer !== null) window.clearTimeout(animTimer)
  resizeObs?.disconnect()
  resizeObs = null
  chartInstance?.dispose()
  chartInstance = null
})
</script>

<style scoped>
.kg-card {
  width: 100%;
  border-radius: 12px;
  border: 1px solid var(--c-border);
  background: var(--c-panel);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.kg-card.fullscreen {
  position: fixed;
  inset: 14px;
  width: auto;
  z-index: 250;
  box-shadow: 0 24px 60px rgba(15, 23, 42, 0.35);
}
.kg-head {
  padding: 9px 12px;
  background: linear-gradient(90deg, #eff6ff 0%, #f8fafc 100%);
  border-bottom: 1px solid var(--c-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}
.kg-card.dark .kg-head {
  background: #0f172a;
  border-color: #1e293b;
  color: #f8fafc;
}
.kg-title-wrap {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
}
.kg-badge {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(76, 142, 218, 0.14);
  color: #1d4ed8;
  border: 1px solid rgba(76, 142, 218, 0.35);
}
.kg-card.dark .kg-badge {
  color: #93c5fd;
  border-color: rgba(147, 197, 253, 0.35);
}
.kg-title {
  font-size: 13.5px;
}
.kg-counts {
  font-size: 11.5px;
  color: var(--c-text-muted);
}
.kg-card.dark .kg-counts {
  color: #94a3b8;
}
.kg-tools {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
}
.kg-layout-switch {
  display: inline-flex;
  background: #e2e8f0;
  padding: 2px;
  border-radius: 7px;
  gap: 2px;
}
.kg-card.dark .kg-layout-switch {
  background: #1e293b;
}
.kg-layout-btn {
  height: 24px;
  padding: 0 8px;
  font-size: 11.5px;
  font-weight: 600;
  color: #475569;
  border-radius: 5px;
  cursor: pointer;
  transition: all 0.15s;
}
.kg-card.dark .kg-layout-btn {
  color: #94a3b8;
}
.kg-layout-btn.on {
  background: #ffffff;
  color: #1d4ed8;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.14);
}
.kg-card.dark .kg-layout-btn.on {
  background: #334155;
  color: #bfdbfe;
}
.kg-search {
  height: 26px;
  width: 128px;
  padding: 0 8px;
  font-size: 11.5px;
  border-radius: 6px;
  border: 1px solid var(--c-border);
  background: var(--c-panel);
  color: var(--c-text);
}
.kg-doc-select {
  height: 26px;
  max-width: 185px;
  padding: 0 6px;
  font-size: 11.5px;
  border-radius: 6px;
  border: 1px solid var(--c-border);
  background: var(--c-panel);
  color: var(--c-text);
}
.kg-lbl-chk {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-size: 11.5px;
  color: var(--c-text-muted);
  cursor: pointer;
  margin: 0 2px;
}
.kg-lbl-chk input {
  accent-color: #2563eb;
}
.kg-btn {
  padding: 2px 8px;
  height: 26px;
  font-size: 11.5px;
  font-weight: 600;
  border-radius: 6px;
  border: 1px solid var(--c-border);
  background: var(--c-panel);
  color: var(--c-text);
  cursor: pointer;
}
.kg-btn.on,
.kg-btn:hover {
  border-color: #2563eb;
  color: #1d4ed8;
}
.kg-legend {
  padding: 6px 12px;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  border-bottom: 1px dashed var(--c-border);
  background: #ffffff;
}
.kg-card.dark .kg-legend {
  background: #0f172a;
  border-color: #1e293b;
}
.kg-legend-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 8px;
  font-size: 11px;
  border-radius: 999px;
  border: 1px solid var(--c-border);
  background: var(--c-bg);
  color: var(--c-text);
  cursor: pointer;
}
.kg-card.dark .kg-legend-pill {
  background: #1e293b;
  border-color: #334155;
  color: #e2e8f0;
}
.kg-legend-pill.active {
  border-color: #2563eb;
  color: #1d4ed8;
  background: #eff6ff;
  font-weight: 600;
}
.kg-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  display: inline-block;
  flex-shrink: 0;
}
.kg-canvas-wrap {
  position: relative;
  width: 100%;
  height: 540px;
  background: #f8fafc;
  cursor: grab;
  overflow: hidden;
}
.kg-canvas-wrap:active {
  cursor: grabbing;
}
.kg-card.tall .kg-canvas-wrap {
  height: 760px;
}
.kg-card.fullscreen .kg-canvas-wrap {
  flex: 1;
  height: auto;
}
.kg-card.dark .kg-canvas-wrap {
  background: #0f172a;
}
.kg-echarts-canvas {
  width: 100%;
  height: 100%;
}
.kg-inspector {
  position: absolute;
  right: 12px;
  bottom: 12px;
  z-index: 20;
  width: min(375px, calc(100% - 24px));
  max-height: calc(100% - 24px);
  overflow-y: auto;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid #cbd5e1;
  background: rgba(255, 255, 255, 0.97);
  backdrop-filter: blur(8px);
  box-shadow: 0 10px 28px rgba(15, 23, 42, 0.18);
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.kg-ins-top {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 12.5px;
  color: #0f172a;
}
.kg-ins-cat {
  font-size: 10.5px;
  padding: 1px 6px;
  border-radius: 4px;
  background: #f1f5f9;
  color: #334155;
  font-weight: 600;
}
.kg-ins-docs {
  font-size: 10.5px;
  color: #047857;
  background: #ecfdf5;
  padding: 1px 6px;
  border-radius: 4px;
  font-weight: 600;
}
.kg-ins-rel-tag {
  font-size: 11px;
  padding: 1px 7px;
  border-radius: 4px;
  background: #eff6ff;
  color: #1d4ed8;
  font-weight: 700;
}
.kg-ins-close {
  margin-left: auto;
  border: none;
  background: transparent;
  cursor: pointer;
  color: #64748b;
  font-size: 15px;
}
.kg-ins-desc {
  font-size: 11.8px;
  line-height: 1.5;
  color: #334155;
}
.kg-ins-rels {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.kg-rel-chip {
  font-size: 10.8px;
  padding: 2px 7px;
  border-radius: 6px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  color: #1e293b;
  text-align: left;
  cursor: pointer;
}
.kg-rel-chip:hover {
  border-color: #2563eb;
  color: #1d4ed8;
}
.kg-evs {
  display: flex;
  flex-direction: column;
  gap: 5px;
  border-top: 1px dashed #e2e8f0;
  padding-top: 6px;
}
.kg-ev-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  background: #f8fafc;
  padding: 5px 7px;
  border-radius: 6px;
  border: 1px solid #e2e8f0;
}
.kg-ev-doc {
  font-size: 11px;
  color: #475569;
  line-height: 1.4;
}
.kg-jump-btn {
  padding: 2px 7px;
  border-radius: 5px;
  background: #2563eb;
  color: #ffffff;
  font-size: 10.5px;
  font-weight: 600;
  flex-shrink: 0;
  cursor: pointer;
}
.kg-ask-btn {
  height: 28px;
  border-radius: 7px;
  background: linear-gradient(90deg, #1d4ed8, #4f46e5);
  color: #ffffff;
  font-size: 11.5px;
  font-weight: 600;
  cursor: pointer;
}
@media (max-width: 768px) {
  .kg-card.fullscreen {
    inset: 0;
    border-radius: 0;
    border: none;
    z-index: 320;
  }
  .kg-head {
    padding: 8px 10px;
    gap: 7px;
  }
  .kg-tools {
    width: 100%;
    flex-wrap: nowrap;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    scrollbar-width: none;
    padding-bottom: 2px;
  }
  .kg-tools::-webkit-scrollbar,
  .kg-legend::-webkit-scrollbar {
    display: none;
  }
  .kg-layout-switch,
  .kg-search,
  .kg-doc-select,
  .kg-lbl-chk,
  .kg-btn {
    flex-shrink: 0;
  }
  .kg-legend {
    flex-wrap: nowrap;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    scrollbar-width: none;
    padding: 6px 10px;
  }
  .kg-legend-pill {
    flex-shrink: 0;
  }
  .kg-canvas-wrap,
  .kg-card.tall .kg-canvas-wrap {
    height: auto;
  }
  .kg-card.fullscreen .kg-canvas-wrap {
    flex: 1;
    min-height: 0;
    position: relative;
  }
  .kg-echarts-canvas {
    height: 300px;
  }
  .kg-card.tall .kg-echarts-canvas {
    height: 330px;
  }
  .kg-card.fullscreen .kg-echarts-canvas {
    height: 100%;
    min-height: 0;
  }
  /* Inline portrait mode: dock inspector cleanly below canvas so graph is NEVER covered */
  .kg-inspector {
    position: static;
    width: 100%;
    max-height: 280px;
    border-radius: 0;
    border: none;
    border-top: 1px solid #cbd5e1;
    box-shadow: none;
  }
  .kg-card.fullscreen .kg-inspector {
    position: absolute;
    left: 8px;
    right: 8px;
    bottom: 8px;
    width: auto;
    max-height: 44%;
    border-radius: 10px;
    border: 1px solid #cbd5e1;
    box-shadow: 0 10px 28px rgba(15, 23, 42, 0.24);
  }
}

.kg-btn-pano {
  background: #eff6ff;
  border-color: #93c5fd;
  color: #1d4ed8;
}

.kg-pano-mask {
  position: fixed;
  inset: 0;
  z-index: 360;
  background: #0f172a;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.kg-pano-stage {
  position: fixed;
  inset: 0;
  display: flex;
  flex-direction: column;
  background: #0f172a;
}

.kg-pano-stage.rotated {
  inset: auto;
  top: 50%;
  left: 50%;
  width: 100dvh;
  height: 100dvw;
  transform: translate(-50%, -50%) rotate(90deg);
}

.kg-pano-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 12px;
  background: rgba(15, 23, 42, 0.94);
  border-bottom: 1px solid #1e293b;
  color: #f8fafc;
  flex-shrink: 0;
}

.kg-pano-title {
  font-size: 12.5px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.kg-pano-acts {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.kg-pano-viewport {
  flex: 1;
  min-height: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  touch-action: none;
  background: #f8fafc;
}

.kg-pano-img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
  transform-origin: center center;
  transition: transform 0.06s linear;
  user-select: none;
}
</style>
