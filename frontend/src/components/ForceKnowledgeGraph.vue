<template>
  <div class="kg-card" :class="{ fullscreen: isFullscreen, tall: tall }">
    <div class="kg-head">
      <div class="kg-title-wrap">
        <span class="kg-badge">力导向知识图谱</span>
        <strong class="kg-title">{{ graph.title || '实体关系网络' }}</strong>
        <span class="kg-counts">
          {{ visibleNodes.length }}/{{ graph.nodes.length }} 实体 · {{ visibleEdges.length }}/{{ graph.edges.length }} 关系
          <template v-if="graph.ontology_version"> · 本体 v{{ graph.ontology_version }}</template>
        </span>
      </div>

      <div class="kg-tools">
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

        <label class="kg-lbl-chk">
          <input v-model="showEdgeLabels" type="checkbox" />
          <span>关系词</span>
        </label>

        <button type="button" class="kg-btn" title="放大" @click="zoomBy(1.18)">＋</button>
        <button type="button" class="kg-btn" title="缩小" @click="zoomBy(0.84)">－</button>
        <button type="button" class="kg-btn" title="重新散开布局" @click="reheatLayout">重排</button>
        <button type="button" class="kg-btn" title="自适应居中" @click="resetView">居中</button>
        <button type="button" class="kg-btn" @click="isFullscreen = !isFullscreen">
          {{ isFullscreen ? '还原' : '全屏' }}
        </button>
      </div>
    </div>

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

    <div
      ref="canvasWrapRef"
      class="kg-svg-wrap"
      @wheel.prevent="onWheel"
      @pointerdown="onBgPointerDown"
      @pointermove="onPointerMove"
      @pointerup="onPointerUp"
      @pointercancel="onPointerUp"
    >
      <svg class="kg-svg" :viewBox="`0 0 ${worldW} ${worldH}`">
        <defs>
          <marker
            id="kg-arrow"
            viewBox="0 0 10 10"
            refX="14"
            refY="5"
            markerWidth="5.5"
            markerHeight="5.5"
            orient="auto-start-reverse"
          >
            <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#94a3b8" />
          </marker>
          <marker
            id="kg-arrow-active"
            viewBox="0 0 10 10"
            refX="14"
            refY="5"
            markerWidth="6"
            markerHeight="6"
            orient="auto-start-reverse"
          >
            <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#2563eb" />
          </marker>
        </defs>

        <g :transform="`translate(${panX}, ${panY}) scale(${scale})`">
          <!-- Edges -->
          <g
            v-for="(e, idx) in simEdges"
            :key="`${e.source}-${e.target}-${e.relation}-${idx}`"
            class="kg-edge-g"
            :opacity="edgeOpacity(e)"
            @click.stop="selectEdge(e)"
          >
            <line
              :x1="edgeEndCoords(e).x1"
              :y1="edgeEndCoords(e).y1"
              :x2="edgeEndCoords(e).x2"
              :y2="edgeEndCoords(e).y2"
              :class="['kg-edge-line', { selected: selectedEdgeKey === edgeKey(e) }]"
              :marker-end="selectedEdgeKey === edgeKey(e) ? 'url(#kg-arrow-active)' : 'url(#kg-arrow)'"
            />
            <text
              v-if="showEdgeLabels && e.relation && (scale >= 0.68 || selectedEdgeKey === edgeKey(e) || selectedNode?.id === e.source || selectedNode?.id === e.target)"
              :x="((nodeById[e.source]?.x ?? 0) + (nodeById[e.target]?.x ?? 0)) / 2"
              :y="((nodeById[e.source]?.y ?? 0) + (nodeById[e.target]?.y ?? 0)) / 2 - 5"
              :class="['kg-edge-lbl', { selected: selectedEdgeKey === edgeKey(e) }]"
              text-anchor="middle"
            >
              {{ e.relation }}
            </text>
          </g>

          <!-- Nodes -->
          <g
            v-for="n in simNodes"
            :key="n.id"
            class="kg-node-g"
            :transform="`translate(${n.x}, ${n.y})`"
            :opacity="nodeOpacity(n)"
            @pointerdown.stop="onNodePointerDown(n, $event)"
            @click.stop="selectNode(n)"
          >
            <circle
              :r="nodeRadius(n) + 4"
              fill="transparent"
            />
            <circle
              :r="nodeRadius(n)"
              :fill="catColor(n.category)"
              :class="['kg-node-circle', { selected: selectedNode?.id === n.id }]"
            />
            <text
              v-if="n.doc_count && n.doc_count > 1"
              y="3.5"
              class="kg-node-badge-num"
              text-anchor="middle"
            >
              {{ n.doc_count }}
            </text>
            <text
              :y="nodeRadius(n) + 14"
              class="kg-node-lbl"
              :style="{ fontSize: `${nodeFontSize(n)}px` }"
              text-anchor="middle"
            >
              {{ n.label }}
            </text>
          </g>
        </g>
      </svg>

      <!-- Floating Node / Triple Inspector -->
      <div v-if="selectedNode || selectedEdge" class="kg-inspector">
        <template v-if="selectedEdge">
          <div class="kg-ins-top">
            <span class="kg-ins-rel-tag">{{ selectedEdge.relation }}</span>
            <strong>{{ nodeById[selectedEdge.source]?.label || selectedEdge.source }}</strong>
            <span>→</span>
            <strong>{{ nodeById[selectedEdge.target]?.label || selectedEdge.target }}</strong>
            <button type="button" class="kg-ins-close" @click="selectedEdge = null">×</button>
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
            <button type="button" class="kg-ins-close" @click="selectedNode = null">×</button>
          </div>
          <div v-if="selectedNode.desc" class="kg-ins-desc">{{ selectedNode.desc }}</div>
          <div v-if="selectedRelations.length" class="kg-ins-rels">
            <button
              v-for="(rel, i) in selectedRelations"
              :key="i"
              type="button"
              class="kg-rel-chip"
              @click="selectEdge(rel.edge)"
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

    <div v-if="graph.summary" class="kg-summary">
      <strong>图谱解读：</strong>{{ graph.summary }}
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { KgEdge, KgEvidenceItem, KgNode, KnowledgeGraphData, LibraryOntology } from '@/types/ocr'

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

interface SimNode extends KgNode {
  x: number
  y: number
  vx: number
  vy: number
  deg: number
}

const PALETTE: Record<string, string> = {
  原典作品: '#2563eb',
  核心人物: '#d97706',
  译者与学者: '#4f46e5',
  出版译本与刊物: '#0284c7',
  故事母题: '#7c3aed',
  文化意象与器物: '#db2777',
  地理空间: '#059669',
  历史时期: '#b45309',
  机构与社团: '#0f766e',
  跨文化事件: '#dc2626',
  文献: '#2563eb',
  概念: '#7c3aed',
  自然现象: '#059669',
  人物: '#d97706',
  事件: '#dc2626',
  地域: '#0891b2',
  学说: '#4f46e5',
}
const HASH_COLORS = ['#2563eb', '#7c3aed', '#059669', '#d97706', '#db2777', '#0891b2', '#dc2626', '#4f46e5']

const simNodes = ref<SimNode[]>([])
const simEdges = ref<KgEdge[]>([])
const selectedNode = ref<SimNode | null>(null)
const selectedEdge = ref<KgEdge | null>(null)
const activeCategory = ref('')
const activeDocId = ref('')
const searchQuery = ref('')
const showEdgeLabels = ref(true)
const isFullscreen = ref(false)
const scale = ref(1)
const panX = ref(0)
const panY = ref(0)
const canvasWrapRef = ref<HTMLElement | null>(null)

let rafId = 0
let alpha = 1.0
let draggingNode: SimNode | null = null
let panning = false
let lastClientX = 0
let lastClientY = 0

function edgeKey(e: KgEdge): string {
  return `${e.source}->${e.target}::${e.relation}`
}
const selectedEdgeKey = computed(() => (selectedEdge.value ? edgeKey(selectedEdge.value) : ''))

const visibleNodes = computed(() => {
  const docF = activeDocId.value
  const nodes = props.graph.nodes || []
  if (!docF) return nodes
  const matchedIds = new Set(
    nodes.filter((n) => (n.document_ids || []).includes(docF)).map((n) => n.id)
  )
  // Also include immediate neighbors linked by doc edges so single-project subgraph is complete
  for (const e of props.graph.edges || []) {
    if ((e.document_ids || []).includes(docF)) {
      matchedIds.add(e.source)
      matchedIds.add(e.target)
    }
  }
  return nodes.filter((n) => matchedIds.has(n.id))
})

const visibleEdges = computed(() => {
  const validIds = new Set(visibleNodes.value.map((n) => n.id))
  const docF = activeDocId.value
  return (props.graph.edges || []).filter((e) => {
    if (!validIds.has(e.source) || !validIds.has(e.target)) return false
    if (docF && e.document_ids?.length && !e.document_ids.includes(docF)) return false
    return true
  })
})

// Dynamic spacious SVG world dimensions prevent node crowding regardless of corpus size
const worldW = computed(() => {
  const n = visibleNodes.value.length
  if (n > 60) return 1800
  if (n > 28) return 1380
  return 980
})
const worldH = computed(() => {
  const n = visibleNodes.value.length
  if (n > 60) return 1120
  if (n > 28) return 860
  return 600
})

const nodeById = computed<Record<string, SimNode>>(() => {
  const m: Record<string, SimNode> = {}
  for (const n of simNodes.value) m[n.id] = n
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
  const map = nodeById.value
  return simEdges.value
    .filter((e) => e.source === id || e.target === id)
    .slice(0, 10)
    .map((e) => ({
      edge: e,
      text: `${map[e.source]?.label || e.source} —[${e.relation}]→ ${map[e.target]?.label || e.target}`,
    }))
})

function catColor(cat: string): string {
  const custom = props.ontology?.entity_types?.find((t) => t.name === cat)?.color
  if (custom) return custom
  if (PALETTE[cat]) return PALETTE[cat]
  let h = 0
  for (let i = 0; i < cat.length; i++) h = (h * 31 + cat.charCodeAt(i)) >>> 0
  return HASH_COLORS[h % HASH_COLORS.length]
}

function nodeRadius(n: SimNode): number {
  const metric = Math.max(1, Number(n.weight) || 2) + (n.deg || 0) * 0.75 + Math.max(0, (n.doc_count || 1) - 1) * 0.9
  return Math.round(Math.min(28, Math.max(12, 10 + Math.sqrt(metric) * 4.1)))
}

function nodeFontSize(n: SimNode): number {
  const r = nodeRadius(n)
  return r >= 22 ? 12.5 : r >= 17 ? 11.5 : 10.5
}

function matchesSearch(n: SimNode): boolean {
  const q = searchQuery.value.toLowerCase()
  if (!q) return true
  return (
    (n.label || '').toLowerCase().includes(q) ||
    (n.category || '').toLowerCase().includes(q) ||
    (n.desc || '').toLowerCase().includes(q) ||
    (n.aliases || []).some((a) => a.toLowerCase().includes(q))
  )
}

function nodeOpacity(n: SimNode): number {
  if (activeCategory.value && (n.category || '故事母题') !== activeCategory.value) return 0.2
  if (searchQuery.value) {
    if (matchesSearch(n)) return 1
    // Also highlight neighbors connected to a matched node
    const q = searchQuery.value.toLowerCase()
    const nbrHit = simEdges.value.some((e) => {
      if (e.source !== n.id && e.target !== n.id) return false
      const other = e.source === n.id ? nodeById.value[e.target] : nodeById.value[e.source]
      return (other && matchesSearch(other)) || (e.relation || '').toLowerCase().includes(q)
    })
    return nbrHit ? 0.85 : 0.16
  }
  return 1
}

function edgeOpacity(e: KgEdge): number {
  if (selectedEdgeKey.value === edgeKey(e)) return 1
  const m = nodeById.value
  const s = m[e.source]
  const t = m[e.target]
  if (activeCategory.value) {
    const hit =
      (s?.category || '故事母题') === activeCategory.value ||
      (t?.category || '故事母题') === activeCategory.value
    return hit ? 0.92 : 0.12
  }
  if (searchQuery.value) {
    const q = searchQuery.value.toLowerCase()
    const hit = (s && matchesSearch(s)) || (t && matchesSearch(t)) || (e.relation || '').toLowerCase().includes(q)
    return hit ? 0.95 : 0.1
  }
  return 0.78
}

function edgeEndCoords(e: KgEdge): { x1: number; y1: number; x2: number; y2: number } {
  const s = nodeById.value[e.source]
  const t = nodeById.value[e.target]
  if (!s || !t) return { x1: 0, y1: 0, x2: 0, y2: 0 }
  const dx = t.x - s.x
  const dy = t.y - s.y
  const dist = Math.max(1, Math.hypot(dx, dy))
  const r1 = nodeRadius(s) + 2
  const r2 = nodeRadius(t) + 6
  return {
    x1: s.x + (dx / dist) * r1,
    y1: s.y + (dy / dist) * r1,
    x2: t.x - (dx / dist) * r2,
    y2: t.y - (dy / dist) * r2,
  }
}

function selectNode(n: SimNode) {
  selectedEdge.value = null
  selectedNode.value = n
}

function selectEdge(e: KgEdge) {
  selectedNode.value = null
  selectedEdge.value = e
}

function emitJump(ev: KgEvidenceItem) {
  if (!ev.document_id) return
  emit('jump', {
    document_id: ev.document_id,
    page_index: ev.page_index ?? Math.max(0, (ev.page_number || 1) - 1),
    block_id: ev.block_id || '',
  })
}

function askNodeInAgent(n: SimNode) {
  emit(
    'ask-agent',
    `请启用 GraphRAG 结合本体知识图谱与馆藏文献原文，深入梳理实体「${n.label}」（${n.category}）的多文献关联网络、关键事件与文化研究意义。`
  )
}

function askEdgeInAgent(e: KgEdge) {
  const sn = nodeById.value[e.source]?.label || e.source
  const tn = nodeById.value[e.target]?.label || e.target
  emit(
    'ask-agent',
    `请启用 GraphRAG 结合知识图谱三元组「${sn} —[${e.relation}]→ ${tn}」及关联文献依据，详细考证二者之间的历史/文本脉络与多跳延伸关系。`
  )
}

function initSimulation() {
  cancelAnimationFrame(rafId)
  const nodes = visibleNodes.value
  const edges = visibleEdges.value
  const degMap = new Map<string, number>()
  for (const e of edges) {
    degMap.set(e.source, (degMap.get(e.source) || 0) + 1)
    degMap.set(e.target, (degMap.get(e.target) || 0) + 1)
  }

  const w = worldW.value
  const h = worldH.value
  const nLen = Math.max(1, nodes.length)
  const spiralSpread = Math.min(w, h) * 0.41

  // Golden-angle Fibonacci spiral placement distributes nodes evenly before physics converges
  simNodes.value = nodes.map((nd, idx) => {
    const theta = idx * 2.39996323
    const ratio = Math.sqrt((idx + 0.6) / nLen)
    const r = ratio * spiralSpread
    return {
      ...nd,
      deg: degMap.get(nd.id) || 1,
      x: Math.max(70, Math.min(w - 70, w / 2 + Math.cos(theta) * r * 1.25)),
      y: Math.max(60, Math.min(h - 60, h / 2 + Math.sin(theta) * r * 0.92)),
      vx: 0,
      vy: 0,
    }
  })

  simEdges.value = edges
  selectedNode.value = null
  selectedEdge.value = null
  scale.value = 1
  panX.value = 0
  panY.value = 0
  alpha = 1.0
  stepPhysics()
}

function stepPhysics() {
  const nodes = simNodes.value
  const edges = simEdges.value
  const nCnt = nodes.length
  const w = worldW.value
  const h = worldH.value
  const map: Record<string, SimNode> = {}
  for (const n of nodes) map[n.id] = n

  if (alpha > 0.012 || draggingNode) {
    const repulse = 9200 + nCnt * 130
    // 1. Strong pairwise repulsion + strict anti-overlap separation constraint
    for (let i = 0; i < nCnt; i++) {
      const a = nodes[i]
      const ra = nodeRadius(a)
      for (let j = i + 1; j < nCnt; j++) {
        const b = nodes[j]
        const rb = nodeRadius(b)
        let dx = b.x - a.x
        let dy = b.y - a.y
        const distSq = dx * dx + dy * dy + 24
        const dist = Math.sqrt(distSq)
        const ux = dx / dist
        const uy = dy / dist

        // Long-range electrostatic spread force
        const f = (repulse / distSq) * Math.max(0.28, alpha)
        if (a !== draggingNode) {
          a.vx -= ux * f
          a.vy -= uy * f
        }
        if (b !== draggingNode) {
          b.vx += ux * f
          b.vy += uy * f
        }

        // Strict minimum clearance (circles + label padding) so nodes NEVER overlap
        const minGap = ra + rb + 68
        if (dist < minGap) {
          const push = (minGap - dist) * 0.42
          if (a !== draggingNode && b !== draggingNode) {
            a.x -= ux * push * 0.5
            a.y -= uy * push * 0.5
            b.x += ux * push * 0.5
            b.y += uy * push * 0.5
          } else if (a === draggingNode) {
            b.x += ux * push
            b.y += uy * push
          } else {
            a.x -= ux * push
            a.y -= uy * push
          }
        }
      }
    }

    // 2. Elastic edge springs with spacious rest length scaled by node degree
    const springK = 0.024
    for (const e of edges) {
      const s = map[e.source]
      const t = map[e.target]
      if (!s || !t) continue
      const dx = t.x - s.x
      const dy = t.y - s.y
      const dist = Math.max(1, Math.sqrt(dx * dx + dy * dy))
      const restLen = 168 + Math.min(95, (s.deg + t.deg) * 6)
      const force = (dist - restLen) * springK
      const fx = (dx / dist) * force
      const fy = (dy / dist) * force
      if (s !== draggingNode) {
        s.vx += fx
        s.vy += fy
      }
      if (t !== draggingNode) {
        t.vx -= fx
        t.vy -= fy
      }
    }

    // 3. Soft boundary containment + gentle centering
    for (const n of nodes) {
      if (n === draggingNode) continue
      n.vx += (w / 2 - n.x) * 0.0055
      n.vy += (h / 2 - n.y) * 0.0065
      n.vx *= 0.8
      n.vy *= 0.8
      const pad = nodeRadius(n) + 46
      n.x = Math.max(pad, Math.min(w - pad, n.x + n.vx))
      n.y = Math.max(pad, Math.min(h - pad - 12, n.y + n.vy))
    }

    alpha = draggingNode ? Math.max(alpha, 0.36) : alpha * 0.972
    rafId = requestAnimationFrame(stepPhysics)
  }
}

function reheatLayout() {
  initSimulation()
}

function zoomBy(factor: number) {
  scale.value = Math.max(0.45, Math.min(2.8, Number((scale.value * factor).toFixed(2))))
}

function resetView() {
  scale.value = 1
  panX.value = 0
  panY.value = 0
}

function onWheel(ev: WheelEvent) {
  zoomBy(ev.deltaY < 0 ? 1.12 : 0.9)
}

function clientToSvgDelta(dx: number, dy: number): [number, number] {
  const el = canvasWrapRef.value
  if (!el) return [dx, dy]
  const rect = el.getBoundingClientRect()
  const kx = worldW.value / Math.max(1, rect.width)
  const ky = worldH.value / Math.max(1, rect.height)
  return [(dx * kx) / scale.value, (dy * ky) / scale.value]
}

function onNodePointerDown(n: SimNode, ev: PointerEvent) {
  draggingNode = n
  selectNode(n)
  lastClientX = ev.clientX
  lastClientY = ev.clientY
  alpha = Math.max(alpha, 0.45)
  cancelAnimationFrame(rafId)
  stepPhysics()
}

function onBgPointerDown(ev: PointerEvent) {
  panning = true
  lastClientX = ev.clientX
  lastClientY = ev.clientY
}

function onPointerMove(ev: PointerEvent) {
  const dx = ev.clientX - lastClientX
  const dy = ev.clientY - lastClientY
  lastClientX = ev.clientX
  lastClientY = ev.clientY
  if (draggingNode) {
    const [sx, sy] = clientToSvgDelta(dx, dy)
    draggingNode.x = Math.max(48, Math.min(worldW.value - 48, draggingNode.x + sx))
    draggingNode.y = Math.max(48, Math.min(worldH.value - 54, draggingNode.y + sy))
  } else if (panning) {
    panX.value += dx * 0.9
    panY.value += dy * 0.9
  }
}

function onPointerUp() {
  draggingNode = null
  panning = false
}

watch([() => props.graph, activeDocId], initSimulation, { deep: true })
onMounted(initSimulation)
onBeforeUnmount(() => cancelAnimationFrame(rafId))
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
  box-shadow: 0 24px 60px rgba(15, 23, 42, 0.3);
}
.kg-head {
  padding: 9px 12px;
  background: var(--c-panel-subtle, #f8fafc);
  border-bottom: 1px solid var(--c-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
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
  background: rgba(124, 58, 237, 0.12);
  color: #6d28d9;
  border: 1px solid rgba(124, 58, 237, 0.28);
}
.kg-title {
  font-size: 13.5px;
  color: var(--c-text);
}
.kg-counts {
  font-size: 11.5px;
  color: var(--c-text-muted);
}
.kg-tools {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
}
.kg-search {
  height: 26px;
  width: 132px;
  padding: 0 8px;
  font-size: 11.5px;
  border-radius: 6px;
  border: 1px solid var(--c-border);
  background: var(--c-panel);
  color: var(--c-text);
}
.kg-doc-select {
  height: 26px;
  max-width: 195px;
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
  accent-color: #6d28d9;
}
.kg-btn {
  padding: 2px 8px;
  height: 26px;
  font-size: 11.5px;
  border-radius: 6px;
  border: 1px solid var(--c-border);
  background: var(--c-panel);
  color: var(--c-text);
  cursor: pointer;
}
.kg-btn:hover {
  border-color: var(--c-accent);
  color: var(--c-accent);
}
.kg-legend {
  padding: 6px 12px;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  border-bottom: 1px dashed var(--c-border);
  background: #fafbff;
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
  color: var(--c-text-muted);
  cursor: pointer;
}
.kg-legend-pill.active {
  border-color: #6d28d9;
  color: #5b21b6;
  background: #f5f3ff;
  font-weight: 600;
}
.kg-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  display: inline-block;
  flex-shrink: 0;
}
.kg-svg-wrap {
  position: relative;
  width: 100%;
  height: 390px;
  background: radial-gradient(circle at center, rgba(148, 163, 184, 0.1) 1px, transparent 1px);
  background-size: 20px 20px;
  cursor: grab;
  touch-action: none;
  user-select: none;
}
.kg-card.tall .kg-svg-wrap {
  height: 540px;
}
.kg-card.fullscreen .kg-svg-wrap {
  flex: 1;
  height: auto;
}
.kg-svg-wrap:active {
  cursor: grabbing;
}
.kg-svg {
  width: 100%;
  height: 100%;
  display: block;
}
.kg-edge-g {
  cursor: pointer;
}
.kg-edge-line {
  stroke: #94a3b8;
  stroke-width: 1.5;
  transition: stroke 0.15s, stroke-width 0.15s;
}
.kg-edge-line.selected {
  stroke: #2563eb;
  stroke-width: 2.6;
}
.kg-edge-lbl {
  font-size: 9.5px;
  fill: #64748b;
  paint-order: stroke;
  stroke: #ffffff;
  stroke-width: 3.5px;
}
.kg-edge-lbl.selected {
  fill: #1d4ed8;
  font-weight: 700;
}
.kg-node-g {
  cursor: pointer;
}
.kg-node-circle {
  stroke: #ffffff;
  stroke-width: 2.4;
  filter: drop-shadow(0 2px 5px rgba(15, 23, 42, 0.18));
  transition: stroke 0.15s;
}
.kg-node-circle.selected {
  stroke: #0f172a;
  stroke-width: 3.2;
}
.kg-node-badge-num {
  font-size: 9.5px;
  font-weight: 700;
  fill: #ffffff;
  pointer-events: none;
}
.kg-node-lbl {
  font-weight: 600;
  fill: #1e293b;
  paint-order: stroke;
  stroke: #ffffff;
  stroke-width: 4px;
}
.kg-inspector {
  position: absolute;
  right: 12px;
  bottom: 12px;
  z-index: 20;
  width: min(370px, calc(100% - 24px));
  max-height: calc(100% - 24px);
  overflow-y: auto;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid #cbd5e1;
  background: rgba(255, 255, 255, 0.96);
  backdrop-filter: blur(8px);
  box-shadow: 0 10px 26px rgba(15, 23, 42, 0.16);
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
  color: var(--c-text-muted);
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
  background: linear-gradient(90deg, #5b21b6, #2563eb);
  color: #ffffff;
  font-size: 11.5px;
  font-weight: 600;
  cursor: pointer;
}
.kg-summary {
  padding: 9px 12px;
  border-top: 1px solid var(--c-border);
  background: var(--c-panel-subtle, #f8fafc);
  font-size: 12.2px;
  line-height: 1.55;
  color: var(--c-text);
}
@media (max-width: 768px) {
  .kg-svg-wrap,
  .kg-card.tall .kg-svg-wrap {
    height: 320px;
  }
  .kg-inspector {
    right: 8px;
    left: 8px;
    width: auto;
    bottom: 8px;
  }
}
</style>
