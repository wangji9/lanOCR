<template>
  <div class="kg-card" :class="{ fullscreen: isFullscreen }">
    <div class="kg-head">
      <div class="kg-title-wrap">
        <span class="kg-badge">力导向知识图谱</span>
        <strong class="kg-title">{{ graph.title || '实体关系网络' }}</strong>
        <span class="kg-counts">{{ graph.nodes.length }} 节点 · {{ graph.edges.length }} 关系</span>
      </div>
      <div class="kg-tools">
        <button type="button" class="kg-btn" title="放大" @click="zoomBy(1.18)">＋</button>
        <button type="button" class="kg-btn" title="缩小" @click="zoomBy(0.84)">－</button>
        <button type="button" class="kg-btn" title="重新布局" @click="reheatLayout">重排</button>
        <button type="button" class="kg-btn" title="重置视角" @click="resetView">居中</button>
        <button type="button" class="kg-btn" @click="isFullscreen = !isFullscreen">
          {{ isFullscreen ? '还原' : '全屏' }}
        </button>
      </div>
    </div>

    <div class="kg-legend">
      <button
        v-for="cat in categories"
        :key="cat"
        type="button"
        class="kg-legend-pill"
        :class="{ active: activeCategory === cat }"
        @click="activeCategory = activeCategory === cat ? '' : cat"
      >
        <span class="kg-dot" :style="{ background: catColor(cat) }" />
        <span>{{ cat }}</span>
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
      <svg class="kg-svg" :viewBox="`0 0 ${W} ${H}`">
        <defs>
          <marker
            id="kg-arrow"
            viewBox="0 0 10 10"
            refX="18"
            refY="5"
            markerWidth="5.5"
            markerHeight="5.5"
            orient="auto-start-reverse"
          >
            <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#94a3b8" />
          </marker>
        </defs>

        <g :transform="`translate(${panX}, ${panY}) scale(${scale})`">
          <!-- Edges -->
          <g v-for="(e, idx) in simEdges" :key="`${e.source}-${e.target}-${idx}`" :opacity="edgeOpacity(e)">
            <line
              :x1="nodeById[e.source]?.x ?? 0"
              :y1="nodeById[e.source]?.y ?? 0"
              :x2="nodeById[e.target]?.x ?? 0"
              :y2="nodeById[e.target]?.y ?? 0"
              class="kg-edge-line"
              marker-end="url(#kg-arrow)"
            />
            <text
              v-if="e.relation"
              :x="((nodeById[e.source]?.x ?? 0) + (nodeById[e.target]?.x ?? 0)) / 2"
              :y="((nodeById[e.source]?.y ?? 0) + (nodeById[e.target]?.y ?? 0)) / 2 - 4"
              class="kg-edge-lbl"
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
            @click.stop="selectedNode = n"
          >
            <circle
              :r="nodeRadius(n)"
              :fill="catColor(n.category)"
              :class="['kg-node-circle', { selected: selectedNode?.id === n.id }]"
            />
            <text
              :y="nodeRadius(n) + 13"
              class="kg-node-lbl"
              text-anchor="middle"
            >
              {{ n.label }}
            </text>
          </g>
        </g>
      </svg>
    </div>

    <div v-if="selectedNode" class="kg-inspector">
      <div class="kg-ins-top">
        <span class="kg-dot" :style="{ background: catColor(selectedNode.category) }" />
        <strong>{{ selectedNode.label }}</strong>
        <span class="kg-ins-cat">{{ selectedNode.category }}</span>
        <button type="button" class="kg-ins-close" @click="selectedNode = null">×</button>
      </div>
      <div v-if="selectedNode.desc" class="kg-ins-desc">{{ selectedNode.desc }}</div>
      <div v-if="selectedRelations.length" class="kg-ins-rels">
        <span v-for="(rel, i) in selectedRelations" :key="i" class="kg-rel-chip">{{ rel }}</span>
      </div>
    </div>

    <div v-if="graph.summary" class="kg-summary">
      <strong>图谱解读：</strong>{{ graph.summary }}
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { KgEdge, KgNode, KnowledgeGraphData } from '@/types/ocr'

const props = defineProps<{
  graph: KnowledgeGraphData
}>()

interface SimNode extends KgNode {
  x: number
  y: number
  vx: number
  vy: number
}

const W = 720
const H = 390
const PALETTE: Record<string, string> = {
  文献: '#2563eb',
  概念: '#7c3aed',
  自然现象: '#059669',
  人物: '#d97706',
  事件: '#dc2626',
  地域: '#0891b2',
  学说: '#4f46e5',
}

const simNodes = ref<SimNode[]>([])
const simEdges = ref<KgEdge[]>([])
const selectedNode = ref<SimNode | null>(null)
const activeCategory = ref('')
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

const nodeById = computed<Record<string, SimNode>>(() => {
  const m: Record<string, SimNode> = {}
  for (const n of simNodes.value) m[n.id] = n
  return m
})

const categories = computed(() => {
  const set = new Set<string>()
  for (const n of simNodes.value) set.add(n.category || '概念')
  return Array.from(set)
})

const selectedRelations = computed(() => {
  if (!selectedNode.value) return []
  const id = selectedNode.value.id
  const map = nodeById.value
  return simEdges.value
    .filter((e) => e.source === id || e.target === id)
    .slice(0, 8)
    .map((e) => `${map[e.source]?.label || e.source} —[${e.relation}]→ ${map[e.target]?.label || e.target}`)
})

function catColor(cat: string): string {
  return PALETTE[cat] || '#475569'
}

function nodeRadius(n: SimNode): number {
  return 10 + Math.min(5, Math.max(1, Number(n.weight) || 2)) * 2.2
}

function nodeOpacity(n: SimNode): number {
  if (!activeCategory.value) return 1
  return (n.category || '概念') === activeCategory.value ? 1 : 0.25
}

function edgeOpacity(e: KgEdge): number {
  if (!activeCategory.value) return 0.85
  const m = nodeById.value
  const hit =
    (m[e.source]?.category || '概念') === activeCategory.value ||
    (m[e.target]?.category || '概念') === activeCategory.value
  return hit ? 0.95 : 0.14
}

function initSimulation() {
  cancelAnimationFrame(rafId)
  const nodes = props.graph.nodes || []
  const nLen = Math.max(1, nodes.length)
  simNodes.value = nodes.map((nd, idx) => {
    const angle = (idx / nLen) * Math.PI * 2
    const rad = Math.min(W, H) * 0.28 + (idx % 3) * 18
    return {
      ...nd,
      x: W / 2 + Math.cos(angle) * rad,
      y: H / 2 + Math.sin(angle) * rad,
      vx: 0,
      vy: 0,
    }
  })
  const valid = new Set(simNodes.value.map((n) => n.id))
  simEdges.value = (props.graph.edges || []).filter((e) => valid.has(e.source) && valid.has(e.target))
  selectedNode.value = null
  alpha = 1.0
  stepPhysics()
}

function stepPhysics() {
  const nodes = simNodes.value
  const edges = simEdges.value
  const map: Record<string, SimNode> = {}
  for (const n of nodes) map[n.id] = n

  if (alpha > 0.015 || draggingNode) {
    const repulse = 3200
    for (let i = 0; i < nodes.length; i++) {
      const a = nodes[i]
      for (let j = i + 1; j < nodes.length; j++) {
        const b = nodes[j]
        let dx = b.x - a.x
        let dy = b.y - a.y
        const distSq = dx * dx + dy * dy + 16
        const dist = Math.sqrt(distSq)
        const f = (repulse / distSq) * Math.max(0.25, alpha)
        dx /= dist
        dy /= dist
        if (a !== draggingNode) {
          a.vx -= dx * f
          a.vy -= dy * f
        }
        if (b !== draggingNode) {
          b.vx += dx * f
          b.vy += dy * f
        }
      }
    }

    const restLen = 115
    const springK = 0.032
    for (const e of edges) {
      const s = map[e.source]
      const t = map[e.target]
      if (!s || !t) continue
      const dx = t.x - s.x
      const dy = t.y - s.y
      const dist = Math.max(1, Math.sqrt(dx * dx + dy * dy))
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

    for (const n of nodes) {
      if (n === draggingNode) continue
      n.vx += (W / 2 - n.x) * 0.012
      n.vy += (H / 2 - n.y) * 0.014
      n.vx *= 0.82
      n.vy *= 0.82
      n.x = Math.max(36, Math.min(W - 36, n.x + n.vx))
      n.y = Math.max(28, Math.min(H - 36, n.y + n.vy))
    }

    alpha = draggingNode ? Math.max(alpha, 0.35) : alpha * 0.975
    rafId = requestAnimationFrame(stepPhysics)
  }
}

function reheatLayout() {
  initSimulation()
}

function zoomBy(factor: number) {
  scale.value = Math.max(0.55, Math.min(2.4, Number((scale.value * factor).toFixed(2))))
}

function resetView() {
  scale.value = 1
  panX.value = 0
  panY.value = 0
}

function onWheel(ev: WheelEvent) {
  zoomBy(ev.deltaY < 0 ? 1.1 : 0.91)
}

function clientToSvgDelta(dx: number, dy: number): [number, number] {
  const el = canvasWrapRef.value
  if (!el) return [dx, dy]
  const rect = el.getBoundingClientRect()
  const kx = W / Math.max(1, rect.width)
  const ky = H / Math.max(1, rect.height)
  return [(dx * kx) / scale.value, (dy * ky) / scale.value]
}

function onNodePointerDown(n: SimNode, ev: PointerEvent) {
  draggingNode = n
  selectedNode.value = n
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
    draggingNode.x = Math.max(30, Math.min(W - 30, draggingNode.x + sx))
    draggingNode.y = Math.max(24, Math.min(H - 32, draggingNode.y + sy))
  } else if (panning) {
    panX.value += dx * 0.8
    panY.value += dy * 0.8
  }
}

function onPointerUp() {
  draggingNode = null
  panning = false
}

watch(() => props.graph, initSimulation, { deep: true })
onMounted(initSimulation)
onBeforeUnmount(() => cancelAnimationFrame(rafId))
</script>

<style scoped>
.kg-card {
  width: 96%;
  border-radius: 12px;
  border: 1px solid var(--c-border);
  background: var(--c-panel);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.kg-card.fullscreen {
  position: fixed;
  inset: 20px;
  width: auto;
  z-index: 120;
  box-shadow: 0 24px 60px rgba(15, 23, 42, 0.28);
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
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(124, 58, 237, 0.12);
  color: #6d28d9;
  border: 1px solid rgba(124, 58, 237, 0.28);
}
.kg-title {
  font-size: 13px;
  color: var(--c-text);
}
.kg-counts {
  font-size: 11.5px;
  color: var(--c-text-muted);
}
.kg-tools {
  display: flex;
  gap: 5px;
}
.kg-btn {
  padding: 2px 8px;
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
  border-color: var(--c-accent);
  color: var(--c-accent);
  background: var(--c-accent-soft);
}
.kg-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  display: inline-block;
  flex-shrink: 0;
}
.kg-svg-wrap {
  width: 100%;
  height: 320px;
  background: radial-gradient(circle at center, rgba(148, 163, 184, 0.08) 1px, transparent 1px);
  background-size: 18px 18px;
  cursor: grab;
  touch-action: none;
  user-select: none;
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
.kg-edge-line {
  stroke: #94a3b8;
  stroke-width: 1.4;
}
.kg-edge-lbl {
  font-size: 9.5px;
  fill: #64748b;
  paint-order: stroke;
  stroke: #ffffff;
  stroke-width: 3px;
}
.kg-node-g {
  cursor: pointer;
}
.kg-node-circle {
  stroke: #ffffff;
  stroke-width: 2.2;
  transition: stroke 0.15s;
}
.kg-node-circle.selected {
  stroke: #0f172a;
  stroke-width: 3;
}
.kg-node-lbl {
  font-size: 11px;
  font-weight: 600;
  fill: #1e293b;
  paint-order: stroke;
  stroke: #ffffff;
  stroke-width: 3.5px;
}
.kg-inspector {
  padding: 8px 12px;
  border-top: 1px dashed var(--c-border);
  background: var(--c-bg);
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.kg-ins-top {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 12.5px;
}
.kg-ins-cat {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  color: var(--c-text-muted);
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
  font-size: 12px;
  color: var(--c-text-muted);
}
.kg-ins-rels {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.kg-rel-chip {
  font-size: 11px;
  padding: 2px 7px;
  border-radius: 6px;
  background: var(--c-panel);
  border: 1px solid var(--c-border);
  color: var(--c-text);
}
.kg-summary {
  padding: 9px 12px;
  border-top: 1px solid var(--c-border);
  background: var(--c-panel-subtle, #f8fafc);
  font-size: 12.5px;
  line-height: 1.55;
  color: var(--c-text);
}
@media (max-width: 768px) {
  .kg-card {
    width: 100%;
  }
  .kg-svg-wrap {
    height: 270px;
  }
}
</style>
