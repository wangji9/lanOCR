<template>
  <div
    class="geo-card"
    :class="{
      fullscreen: isFullscreen,
      'landscape-rotated': isLandscapeView && isPortraitViewport,
      'clean-mode': cleanHud,
      tall: tall,
    }"
  >
    <!-- Header Bar -->
    <div class="geo-head">
      <div class="geo-title-wrap">
        <span class="geo-badge">数字人文时空图谱</span>
        <strong class="geo-title">{{ mapData.title || '文献时空文化与传译图谱' }}</strong>
        <span class="geo-counts">
          {{ filteredPoints.length }}/{{ mapData.points.length }} 坐标
          <template v-if="orderedRoutes.length"> · {{ visibleRoutes.length }}/{{ orderedRoutes.length }} 条流变路径</template>
          <template v-if="mapData.timeline_span"> · {{ mapData.timeline_span }}</template>
        </span>
      </div>

      <div class="geo-tools">
        <div class="layer-switch" role="group" aria-label="底图切换">
          <button
            type="button"
            class="layer-btn"
            :class="{ on: basemap === 'amap_vec' }"
            @click="setBasemap('amap_vec')"
          >
            高德地图
          </button>
          <button
            type="button"
            class="layer-btn"
            :class="{ on: basemap === 'amap_sat' }"
            @click="setBasemap('amap_sat')"
          >
            卫星影像
          </button>
          <button
            type="button"
            class="layer-btn"
            :class="{ on: basemap === 'osm' }"
            @click="setBasemap('osm')"
          >
            国际图
          </button>
        </div>

        <button
          type="button"
          class="geo-btn mobile-only-btn"
          :class="{ on: mobileFiltersOpen }"
          @click="mobileFiltersOpen = !mobileFiltersOpen"
        >
          图层筛选
        </button>
        <button type="button" class="geo-btn" title="适应全部坐标" @click="showAllAndReset">总览</button>
        <button
          type="button"
          class="geo-btn geo-btn-land"
          :class="{ on: isLandscapeView }"
          title="全屏横屏全景浏览地理路径与坐标"
          @click="toggleLandscapeView"
        >
          {{ isLandscapeView ? '退出横屏' : '横屏全览' }}
        </button>
        <button
          v-if="isFullscreen"
          type="button"
          class="geo-btn"
          :class="{ on: cleanHud }"
          title="隐藏底部条带查看纯净全景地图"
          @click="cleanHud = !cleanHud"
        >
          {{ cleanHud ? '显示面板' : '纯净地图' }}
        </button>
        <button type="button" class="geo-btn" @click="toggleFullscreen">
          {{ isFullscreen ? '还原' : '全屏' }}
        </button>
      </div>
    </div>

    <!-- Multi-Layer Digital Humanities Selective Filter Strip (Collapsible on mobile portrait) -->
    <div class="geo-filter-bar" :class="{ 'mob-collapsed': !mobileFiltersOpen }">
      <div class="dh-layers-row">
        <span class="filter-grp-lbl">图层选择：</span>
        <button
          type="button"
          class="dh-chip all"
          :class="{ on: allDimensionsEnabled }"
          @click="toggleAllDimensions"
        >
          全显
        </button>
        <button
          v-for="dim in availableDimensions"
          :key="dim.key"
          type="button"
          class="dh-chip"
          :class="{ on: enabledDimensions.includes(dim.key) }"
          :style="enabledDimensions.includes(dim.key) ? { borderColor: dim.color, background: dim.tint, color: dim.color } : undefined"
          :title="dim.desc"
          @click="toggleDimension(dim.key)"
        >
          <i class="st-dot" :style="{ background: dim.color }" />
          <span>{{ dim.label }}</span>
          <em>{{ dim.count }}</em>
        </button>
      </div>

      <div class="dh-controls-row">
        <label class="toggle-chk">
          <input v-model="showRoutes" type="checkbox" />
          <span>显示路径</span>
        </label>
        <label class="toggle-chk">
          <input v-model="showLabels" type="checkbox" />
          <span>地名标签</span>
        </label>

        <select v-model="activeEra" class="fig-select" aria-label="按时代区间筛选">
          <option value="all">全部时代</option>
          <option value="pre1900">1900年以前</option>
          <option value="1900_1949">1900 — 1949年</option>
          <option value="post1950">1950年及以后</option>
        </select>

        <select v-if="allFigures.length" v-model="activeFigure" class="fig-select" aria-label="按人物或译者筛选">
          <option value="">全部人物/译者 ({{ allFigures.length }})</option>
          <option v-for="fg in allFigures" :key="fg" :value="fg">{{ fg }}</option>
        </select>
      </div>
    </div>

    <!-- Interactive Map Viewport -->
    <div class="geo-canvas-wrap">
      <div
        ref="mapElRef"
        class="geo-leaflet"
        @touchstart="onMapTouchStart"
        @touchmove="onMapTouchMove"
        @touchend="onMapTouchEnd"
      />

      <div v-if="tileWarning" class="tile-warn-pill">
        {{ tileWarning }}
      </div>

      <!-- Selected Route or Point Rich Click-to-Explain Inspector Drawer -->
      <div v-if="selectedRoute || selectedPoint" class="geo-focus-card">
        <!-- ROUTE INSPECTOR -->
        <template v-if="selectedRoute">
          <div class="focus-top">
            <div class="focus-name-row">
              <span class="focus-num" :style="{ background: dimColor(selectedRoute.route_type) }">
                #{{ selectedRoute.order || '→' }}
              </span>
              <strong class="focus-name">
                {{ pointName(selectedRoute.from_id) }} → {{ pointName(selectedRoute.to_id) }}
              </strong>
            </div>
            <button type="button" class="focus-close" title="关闭详情" @click="clearSelection">✕</button>
          </div>

          <div class="focus-meta">
            <span class="stage-tag" :style="{ background: dimTint(selectedRoute.route_type), color: dimColor(selectedRoute.route_type) }">
              {{ dimLabel(selectedRoute.route_type) }}路径
            </span>
            <span v-if="selectedRoute.time_label" class="time-pill">🕒 {{ selectedRoute.time_label }}</span>
            <span v-if="selectedRoute.actor" class="src-pill osm">{{ selectedRoute.actor }}</span>
          </div>

          <p class="focus-interp-title">{{ selectedRoute.label }}</p>
          <p v-if="selectedRoute.interpretation" class="focus-ctx">
            {{ selectedRoute.interpretation }}
          </p>
          <div v-if="selectedRoute.work" class="focus-work-line">关联文献：《{{ selectedRoute.work }}》</div>

          <div v-if="selectedRouteEvidences.length" class="evidences-box">
            <div class="ev-box-head">路径依据与双语引文（{{ selectedRouteEvidences.length }}）</div>
            <div v-for="(ev, eIdx) in selectedRouteEvidences" :key="`${ev.document_id}-${ev.page_index}-${eIdx}`" class="ev-item">
              <div class="ev-item-head">
                <span class="cite-doc" :title="ev.filename">《{{ ev.filename }}》 第 {{ ev.page_number }} 页</span>
                <button type="button" class="jump-btn" @click="emitJumpObj(ev)">定位原文 ↗</button>
              </div>
              <p v-if="ev.excerpt" class="ev-zh">{{ ev.excerpt }}</p>
              <p v-if="ev.orig_excerpt && ev.orig_excerpt !== ev.excerpt" class="ev-orig">{{ ev.orig_excerpt }}</p>
            </div>
          </div>

          <div class="focus-actions">
            <button type="button" class="agent-ask-btn" @click="askAgentAboutRoute(selectedRoute)">
              ✦ 智能体深入追问此传播路径
            </button>
          </div>
        </template>

        <!-- POINT INSPECTOR -->
        <template v-else-if="selectedPoint">
          <div class="focus-top">
            <div class="focus-name-row">
              <span class="focus-num" :style="{ background: dimColor(pointDimension(selectedPoint)) }">
                {{ selectedIndex + 1 }}
              </span>
              <strong class="focus-name">{{ selectedPoint.name }}</strong>
              <span v-if="selectedPoint.modern_name && selectedPoint.modern_name !== selectedPoint.name" class="focus-modern">
                → {{ selectedPoint.modern_name }}
              </span>
            </div>
            <button type="button" class="focus-close" title="关闭详情" @click="clearSelection">✕</button>
          </div>

          <div class="focus-meta">
            <span
              class="stage-tag"
              :style="{ background: dimTint(pointDimension(selectedPoint)), color: dimColor(pointDimension(selectedPoint)) }"
            >
              {{ dimLabel(pointDimension(selectedPoint)) }}
            </span>
            <span v-if="selectedPoint.time_label || selectedPoint.year" class="time-pill">
              🕒 {{ selectedPoint.time_label || `${selectedPoint.year}年` }}
            </span>
            <span class="conf-pill" :class="selectedPoint.confidence === '语境互证' ? 'ctx' : 'direct'">
              {{ selectedPoint.confidence || '依据直证' }}
            </span>
            <span class="src-pill" :class="sourceClass(selectedPoint.source)">{{ selectedPoint.source || '权威地理库' }}</span>
          </div>

          <div v-if="selectedPoint.figures?.length" class="focus-figures">
            <span class="fig-tag-lbl">人物/译者：</span>
            <span v-for="fg in selectedPoint.figures" :key="fg" class="fig-chip">{{ fg }}</span>
          </div>

          <p v-if="selectedPoint.event_summary" class="focus-interp-title">{{ selectedPoint.event_summary }}</p>
          <p v-if="selectedPoint.interpretation && selectedPoint.interpretation !== selectedPoint.event_summary" class="focus-ctx">
            {{ selectedPoint.interpretation }}
          </p>
          <p v-else-if="selectedPoint.context && selectedPoint.context !== selectedPoint.event_summary" class="focus-ctx">
            {{ selectedPoint.context }}
          </p>

          <div class="focus-coord-line">
            <span>{{ formatLatLng(selectedPoint.lat, selectedPoint.lng) }}</span>
            <span v-if="selectedPoint.country">{{ selectedPoint.country }}</span>
          </div>

          <!-- Connected Routes Summary -->
          <div v-if="pointRelatedRoutes.length" class="related-routes-mini">
            <span class="rr-lbl">关联流变：</span>
            <button
              v-for="(rr, rrIdx) in pointRelatedRoutes"
              :key="`rr-${rrIdx}`"
              type="button"
              class="rr-pill"
              @click="focusRoute(rr)"
            >
              {{ pointName(rr.from_id) }} → {{ pointName(rr.to_id) }}（{{ rr.label }}）
            </button>
          </div>

          <!-- Grounded Bilingual Evidences List -->
          <div v-if="selectedPointEvidences.length" class="evidences-box">
            <div class="ev-box-head">文本依据与双语互证（{{ selectedPointEvidences.length }} 处）</div>
            <div v-for="(ev, eIdx) in selectedPointEvidences" :key="`${ev.document_id}-${ev.page_index}-${eIdx}`" class="ev-item">
              <div class="ev-item-head">
                <span class="cite-doc" :title="ev.filename">《{{ ev.filename }}》 第 {{ ev.page_number }} 页</span>
                <button type="button" class="jump-btn" @click="emitJumpObj(ev)">定位原文 ↗</button>
              </div>
              <p v-if="ev.excerpt" class="ev-zh">{{ ev.excerpt }}</p>
              <p v-if="ev.orig_excerpt && ev.orig_excerpt !== ev.excerpt" class="ev-orig">{{ ev.orig_excerpt }}</p>
            </div>
          </div>

          <div class="focus-actions">
            <button type="button" class="agent-ask-btn" @click="askAgentAboutPoint(selectedPoint)">
              ✦ 智能体深入追问此节点考证
            </button>
          </div>
        </template>
      </div>
    </div>

    <!-- Timeline & Cultural Dissemination Playback Controller -->
    <div v-if="timelineSteps.length >= 2" class="playback-bar">
      <div class="pb-controls">
        <button type="button" class="pb-btn primary" @click="togglePlayback">
          {{ isPlaying ? '⏸ 暂停演进' : '▶ 播放时空演进' }}
        </button>
        <button type="button" class="pb-btn" title="上一节点" @click="stepPlayback(-1)">◀</button>
        <button type="button" class="pb-btn" title="下一节点" @click="stepPlayback(1)">▶</button>
        <button type="button" class="pb-btn" @click="showAllAndReset">全览 ({{ timelineSteps.length }})</button>
      </div>

      <div class="pb-track">
        <button
          v-for="(st, sIdx) in timelineSteps"
          :key="st.key"
          type="button"
          class="pb-node"
          :class="{
            active: playbackStep === sIdx,
            visited: playbackStep >= 0 && sIdx <= playbackStep,
          }"
          :title="`${st.timeLabel || `第${sIdx + 1}步`} · ${st.point.name}`"
          @click="jumpToTimelineStep(sIdx)"
        >
          <span class="pb-dot" :style="{ background: dimColor(pointDimension(st.point)) }">{{ sIdx + 1 }}</span>
          <span class="pb-lbl">
            <em v-if="st.timeLabel">{{ st.timeLabel }}</em>
            <strong>{{ st.point.name }}</strong>
          </span>
        </button>
      </div>
    </div>

    <!-- Active Route Cards (Shows Story/Translation/Evolution Details Clearly) -->
    <div v-if="showRoutes && visibleRoutes.length" class="routes-strip">
      <div class="routes-head">
        <strong>故事流转、母题演绎与出版传译路径（{{ visibleRoutes.length }} 条）</strong>
        <span class="routes-tip">点击路径或地图虚线查看依据解释</span>
      </div>
      <div class="routes-list">
        <button
          v-for="(rt, rIdx) in visibleRoutes"
          :key="`${rt.from_id}-${rt.to_id}-${rIdx}`"
          type="button"
          class="route-card"
          :class="{ active: activeRouteKey === routeKey(rt) }"
          @click="focusRoute(rt)"
        >
          <div class="rc-top">
            <span class="rc-order" :style="{ background: dimColor(rt.route_type) }">#{{ rt.order || rIdx + 1 }}</span>
            <span class="rc-path">
              {{ pointName(rt.from_id) }} → {{ pointName(rt.to_id) }}
            </span>
            <span class="rc-dim-pill" :style="{ background: dimTint(rt.route_type), color: dimColor(rt.route_type) }">
              {{ dimLabel(rt.route_type) }}
            </span>
            <span v-if="rt.time_label" class="rc-time">{{ rt.time_label }}</span>
          </div>
          <div class="rc-meta">
            <span class="rc-rel">{{ rt.label }}</span>
            <span v-if="rt.actor" class="rc-actor">人物/译者：{{ rt.actor }}</span>
            <span v-if="rt.work" class="rc-work" :title="rt.work">《{{ rt.work }}》</span>
          </div>
        </button>
      </div>
    </div>

    <div v-if="mapData.summary" class="geo-summary">
      {{ mapData.summary }}
    </div>

    <!-- Clickable Place Chips -->
    <div class="geo-places-bar">
      <button
        v-for="(pt, idx) in filteredPoints"
        :key="pt.id"
        type="button"
        class="place-chip"
        :class="{ active: !selectedRoute && selectedId === pt.id }"
        @click="focusPoint(pt)"
      >
        <span
          class="chip-idx"
          :style="{ background: !selectedRoute && selectedId === pt.id ? dimColor(pointDimension(pt)) : undefined }"
        >
          {{ idx + 1 }}
        </span>
        <span class="chip-name">{{ pt.name }}</span>
        <span class="chip-dim" :style="{ color: dimColor(pointDimension(pt)) }">{{ dimShortLabel(pointDimension(pt)) }}</span>
        <span v-if="pt.year || pt.time_label" class="chip-yr">{{ pt.year || pt.time_label }}</span>
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import type { GeoDimension, GeoEvidenceItem, GeoMapData, GeoMapPoint, GeoMapRoute } from '@/types/ocr'
import { formatLatLng, wgs84ToGcj02 } from '@/utils/geoTransform'

type BasemapKind = 'amap_vec' | 'amap_sat' | 'osm'
type EraKey = 'all' | 'pre1900' | '1900_1949' | 'post1950'

const ALL_DIM_KEYS: GeoDimension[] = ['origin', 'narrative', 'evolution', 'translation', 'cultural']

const DIMENSION_META: Record<
  GeoDimension,
  { label: string; short: string; color: string; tint: string; desc: string }
> = {
  origin: { label: '原典发源', short: '原典', color: '#dc2626', tint: '#fee2e2', desc: '作者故里、典籍成书与源头发生地' },
  narrative: { label: '故事流转', short: '故事', color: '#059669', tint: '#d1fae5', desc: '故事内部人物行迹、事件发生地与叙事空间' },
  evolution: { label: '故事演绎', short: '演绎', color: '#d97706', tint: '#fef3c7', desc: '母题流变、跨语种改写与叙事再创作' },
  translation: { label: '出版传译', short: '传译', color: '#2563eb', tint: '#dbeafe', desc: '外文译本翻译、印行、版刻与出版城市' },
  cultural: { label: '文化传播', short: '传播', color: '#7c3aed', tint: '#ede9fe', desc: '跨文化接受、汉学研究与学术交游场域' },
}

const props = withDefaults(
  defineProps<{
    mapData: GeoMapData
    tall?: boolean
  }>(),
  { tall: false }
)

const emit = defineEmits<{
  (e: 'jump', payload: { document_id: string; page_index: number; block_id: string }): void
  (e: 'ask-agent', prompt: string): void
}>()

const mapElRef = ref<HTMLElement | null>(null)
const basemap = ref<BasemapKind>('amap_vec')
const isFullscreen = ref(false)
const isLandscapeView = ref(false)
const cleanHud = ref(false)
const mobileFiltersOpen = ref(false)
const isPortraitViewport = ref(typeof window !== 'undefined' ? window.innerHeight > window.innerWidth && window.innerWidth <= 900 : false)
const selectedId = ref('')
const activeRouteKey = ref('')
const enabledDimensions = ref<GeoDimension[]>([...ALL_DIM_KEYS])
const showRoutes = ref(true)
const showLabels = ref(true)
const activeEra = ref<EraKey>('all')
const activeFigure = ref('')
const tileWarning = ref('')

// Playback state: -1 means show all; >= 0 highlights steps 0..playbackStep progressively
const playbackStep = ref(-1)
const isPlaying = ref(false)
let playTimer: number | null = null

let mapInstance: L.Map | null = null
let tileLayers: L.Layer[] = []
let overlayGroup: L.LayerGroup | null = null
let resizeObs: ResizeObserver | null = null
let tileErrCount = 0

function normalizeDimensionKey(raw?: string, stage?: string): GeoDimension {
  const s = (raw || '').trim().toLowerCase()
  if (s === 'origin' || s.includes('源') || s.includes('原典')) return 'origin'
  if (s === 'evolution' || s.includes('演绎') || s.includes('流变')) return 'evolution'
  if (s === 'translation' || s.includes('译') || s.includes('出版')) return 'translation'
  if (s === 'cultural' || s.includes('文化') || s.includes('diffus')) return 'cultural'
  if (s === 'narrative' || s.includes('故事') || s.includes('叙事')) return 'narrative'
  if (stage === 'origin') return 'origin'
  if (stage === 'translation') return 'translation'
  if (stage === 'diffusion') return 'cultural'
  return 'narrative'
}

function pointDimension(pt: GeoMapPoint): GeoDimension {
  return normalizeDimensionKey(pt.dimension, pt.stage_type)
}

function dimLabel(raw?: string): string {
  return DIMENSION_META[normalizeDimensionKey(raw)].label
}
function dimShortLabel(raw?: string): string {
  return DIMENSION_META[normalizeDimensionKey(raw)].short
}
function dimColor(raw?: string): string {
  return DIMENSION_META[normalizeDimensionKey(raw)].color
}
function dimTint(raw?: string): string {
  return DIMENSION_META[normalizeDimensionKey(raw)].tint
}

function routeKey(rt: GeoMapRoute): string {
  return `${rt.from_id}-${rt.to_id}-${rt.order ?? 0}-${rt.label}`
}

const allFigures = computed(() => {
  const set = new Set<string>(props.mapData.key_figures || [])
  for (const p of props.mapData.points || []) {
    for (const fg of p.figures || []) set.add(fg)
  }
  return Array.from(set)
})

const availableDimensions = computed(() => {
  const counts: Record<GeoDimension, number> = {
    origin: 0,
    narrative: 0,
    evolution: 0,
    translation: 0,
    cultural: 0,
  }
  for (const p of props.mapData.points || []) {
    counts[pointDimension(p)] += 1
  }
  return ALL_DIM_KEYS.filter((k) => counts[k] > 0).map((k) => ({
    key: k,
    ...DIMENSION_META[k],
    count: counts[k],
  }))
})

const allDimensionsEnabled = computed(() => {
  return availableDimensions.value.every((d) => enabledDimensions.value.includes(d.key))
})

function matchesEra(pt: GeoMapPoint): boolean {
  if (activeEra.value === 'all') return true
  const yr = pt.year
  if (!yr) return false
  if (activeEra.value === 'pre1900') return yr < 1900
  if (activeEra.value === '1900_1949') return yr >= 1900 && yr <= 1949
  return yr >= 1950
}

const filteredPoints = computed(() => {
  const activeDims = new Set(enabledDimensions.value)
  return (props.mapData.points || []).filter((p) => {
    if (!activeDims.has(pointDimension(p))) return false
    if (!matchesEra(p)) return false
    if (activeFigure.value && !(p.figures || []).includes(activeFigure.value)) return false
    return true
  })
})

const orderedRoutes = computed(() => {
  return [...(props.mapData.routes || [])].sort((a, b) => (a.order || 999) - (b.order || 999))
})

const visibleRoutes = computed(() => {
  const allowedIds = new Set(filteredPoints.value.map((p) => p.id))
  const activeDims = new Set(enabledDimensions.value)
  const list = orderedRoutes.value.filter(
    (r) =>
      allowedIds.has(r.from_id) &&
      allowedIds.has(r.to_id) &&
      activeDims.has(normalizeDimensionKey(r.route_type))
  )
  if (playbackStep.value >= 0) {
    const activeIds = new Set(timelineSteps.value.slice(0, playbackStep.value + 1).map((s) => s.point.id))
    return list.filter((r) => activeIds.has(r.from_id) && activeIds.has(r.to_id))
  }
  return list
})

const timelineSteps = computed(() => {
  const pts = filteredPoints.value
  const ptMap = new Map(pts.map((p) => [p.id, p]))
  const orderedIds: string[] = []
  const routeHints = new Map<string, string>()

  for (const r of orderedRoutes.value) {
    if (ptMap.has(r.from_id) && !orderedIds.includes(r.from_id)) orderedIds.push(r.from_id)
    if (ptMap.has(r.to_id) && !orderedIds.includes(r.to_id)) {
      orderedIds.push(r.to_id)
      if (r.time_label) routeHints.set(r.to_id, r.time_label)
    }
  }
  for (const p of pts) {
    if (!orderedIds.includes(p.id)) orderedIds.push(p.id)
  }

  return orderedIds.map((id, idx) => {
    const pt = ptMap.get(id)!
    return {
      key: `${id}-${idx}`,
      point: pt,
      timeLabel: pt.time_label || (pt.year ? `${pt.year}年` : routeHints.get(id) || ''),
    }
  })
})

const selectedIndex = computed(() => filteredPoints.value.findIndex((p) => p.id === selectedId.value))
const selectedPoint = computed(() =>
  selectedIndex.value >= 0 ? filteredPoints.value[selectedIndex.value] : null
)
const selectedRoute = computed(() =>
  activeRouteKey.value ? visibleRoutes.value.find((r) => routeKey(r) === activeRouteKey.value) || null : null
)

const pointRelatedRoutes = computed(() => {
  if (!selectedPoint.value) return []
  const pid = selectedPoint.value.id
  return visibleRoutes.value.filter((r) => r.from_id === pid || r.to_id === pid).slice(0, 4)
})

function buildFallbackEvidence(pt: GeoMapPoint): GeoEvidenceItem[] {
  if (pt.evidences && pt.evidences.length) return pt.evidences
  if (!pt.document_id) return []
  return [
    {
      document_id: pt.document_id,
      filename: pt.filename || '关联文献',
      page_index: pt.page_index ?? Math.max(0, (pt.page_number || 1) - 1),
      page_number: pt.page_number || 1,
      block_id: pt.block_id || '',
      excerpt: pt.excerpt || pt.event_summary || '',
      orig_excerpt: pt.orig_excerpt || '',
    },
  ]
}

const selectedPointEvidences = computed(() => {
  return selectedPoint.value ? buildFallbackEvidence(selectedPoint.value) : []
})

const selectedRouteEvidences = computed(() => {
  if (!selectedRoute.value) return []
  if (selectedRoute.value.evidences?.length) return selectedRoute.value.evidences
  const pts = props.mapData.points || []
  const tgt = pts.find((p) => p.id === selectedRoute.value!.to_id)
  return tgt ? buildFallbackEvidence(tgt) : []
})

function pointName(id: string): string {
  return (props.mapData.points || []).find((p) => p.id === id)?.name || id
}

function displayLatLng(pt: GeoMapPoint): [number, number] {
  if (basemap.value === 'osm') return [pt.lat, pt.lng]
  return wgs84ToGcj02(pt.lat, pt.lng)
}

function sourceClass(src?: string): string {
  if (!src || src.includes('权威')) return 'auth'
  if (src.includes('OSM')) return 'osm'
  return 'est'
}

function escHtml(raw: string): string {
  return (raw || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

/** Generate smooth curved arc points between two geographic coordinates for clear directional paths. */
function buildCurvedArc(a: [number, number], b: [number, number], curveSign = 1): [number, number][] {
  const lat1 = a[0]
  const lng1 = a[1]
  const lat2 = b[0]
  const lng2 = b[1]
  const dLat = lat2 - lat1
  const dLng = lng2 - lng1
  const dist = Math.hypot(dLat, dLng)
  if (dist < 0.05) return [a, b]
  const offset = Math.min(14, dist * 0.22) * curveSign
  const midLat = (lat1 + lat2) / 2 + (-dLng / dist) * offset
  const midLng = (lng1 + lng2) / 2 + (dLat / dist) * offset
  const pts: [number, number][] = []
  const steps = 28
  for (let i = 0; i <= steps; i++) {
    const t = i / steps
    const u = 1 - t
    pts.push([
      u * u * lat1 + 2 * u * t * midLat + t * t * lat2,
      u * u * lng1 + 2 * u * t * midLng + t * t * lng2,
    ])
  }
  return pts
}

function buildTileLayers(kind: BasemapKind): L.Layer[] {
  const attachGuards = (layer: L.TileLayer) => {
    layer.on('tileloadstart', (ev: any) => {
      if (ev?.tile) {
        ev.tile.referrerPolicy = 'no-referrer'
      }
    })
    layer.on('tileerror', () => {
      tileErrCount += 1
      if (tileErrCount >= 6 && kind !== 'osm') {
        tileWarning.value = '高德底图加载受限，已自动切换国际标准底图'
        setBasemap('osm')
      } else if (tileErrCount >= 8) {
        tileWarning.value = '当前网络底图瓦片加载缓慢，坐标点位与传播路径仍可正常交互'
      }
    })
    return layer
  }

  if (kind === 'amap_vec') {
    return [
      attachGuards(
        L.tileLayer(
          'https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=7&x={x}&y={y}&z={z}',
          {
            subdomains: ['1', '2', '3', '4'],
            minNativeZoom: 3,
            minZoom: 2,
            maxZoom: 18,
            attribution: '高德地图',
          }
        )
      ),
    ]
  }

  if (kind === 'amap_sat') {
    const sat = attachGuards(
      L.tileLayer('https://webst0{s}.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}', {
        subdomains: ['1', '2', '3', '4'],
        minNativeZoom: 1,
        minZoom: 2,
        maxZoom: 18,
        attribution: '高德卫星',
      })
    )
    const road = L.tileLayer('https://webst0{s}.is.autonavi.com/appmaptile?style=8&x={x}&y={y}&z={z}', {
      subdomains: ['1', '2', '3', '4'],
      minNativeZoom: 3,
      minZoom: 2,
      maxZoom: 18,
      opacity: 0.9,
    })
    return [sat, road]
  }

  return [
    attachGuards(
      L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
        minZoom: 2,
        maxZoom: 18,
        attribution: 'Esri World Street Map',
      })
    ),
  ]
}

function applyTiles() {
  if (!mapInstance) return
  for (const ly of tileLayers) mapInstance.removeLayer(ly)
  tileErrCount = 0
  tileLayers = buildTileLayers(basemap.value)
  for (const ly of tileLayers) ly.addTo(mapInstance)
}

function renderOverlays(shouldFit = true) {
  if (!mapInstance) return
  if (!overlayGroup) overlayGroup = L.layerGroup().addTo(mapInstance)
  overlayGroup.clearLayers()

  const pts = filteredPoints.value
  const posMap = new Map<string, [number, number]>()
  const latLngs: L.LatLngExpression[] = []
  const visitedSet =
    playbackStep.value >= 0
      ? new Set(timelineSteps.value.slice(0, playbackStep.value + 1).map((s) => s.point.id))
      : null

  pts.forEach((pt) => {
    posMap.set(pt.id, displayLatLng(pt))
  })

  // 1. Draw directional curved routes underneath pins when showRoutes is checked
  if (showRoutes.value) {
    visibleRoutes.value.forEach((rt, rIdx) => {
      const a = posMap.get(rt.from_id)
      const b = posMap.get(rt.to_id)
      if (!a || !b) return
      const rKey = routeKey(rt)
      const isRouteFocus = activeRouteKey.value === rKey
      const routeColor = dimColor(rt.route_type)
      const arcPts = buildCurvedArc(a, b, rIdx % 2 === 0 ? 1 : -1)

      L.polyline(arcPts, {
        color: '#ffffff',
        weight: isRouteFocus ? 6.5 : 4,
        opacity: 0.72,
      }).addTo(overlayGroup!)

      const line = L.polyline(arcPts, {
        color: routeColor,
        weight: isRouteFocus ? 3.8 : 2.5,
        opacity: isRouteFocus ? 1 : 0.85,
        dashArray: '8 6',
        className: 'geo-arc-flow',
      })
      const tipParts = [
        `#${rt.order || rIdx + 1} ${pointName(rt.from_id)} → ${pointName(rt.to_id)}`,
        `[${dimLabel(rt.route_type)}] ${rt.label}`,
        rt.time_label ? `时间：${rt.time_label}` : '',
        rt.actor ? `人物/译者：${rt.actor}` : '',
      ].filter(Boolean)
      line.bindTooltip(escHtml(tipParts.join(' | ')), { sticky: true, direction: 'top' })
      line.on('click', () => focusRoute(rt))
      line.addTo(overlayGroup!)

      const midIdx = Math.floor(arcPts.length * 0.56)
      const p1 = arcPts[Math.max(0, midIdx - 1)]
      const p2 = arcPts[Math.min(arcPts.length - 1, midIdx + 1)]
      const angleDeg = (Math.atan2(p2[1] - p1[1], p2[0] - p1[0]) * 180) / Math.PI
      const arrowIcon = L.divIcon({
        className: 'geo-arc-badge-wrap',
        html: `<div class="geo-arc-arrow" style="--arc-color:${routeColor};transform:rotate(${angleDeg - 90}deg)">▲</div>`,
        iconSize: [16, 16],
        iconAnchor: [8, 8],
      })
      L.marker(arcPts[midIdx], { icon: arrowIcon, interactive: false }).addTo(overlayGroup!)
    })
  }

  // 2. Draw dimension-colored numbered pins with toggleable text labels
  pts.forEach((pt, idx) => {
    const coords = posMap.get(pt.id)!
    const isAct = !activeRouteKey.value && selectedId.value === pt.id
    const isDimmed = visitedSet !== null && !visitedSet.has(pt.id)
    const dimKey = pointDimension(pt)
    const color = dimColor(dimKey)
    const yrBadge = pt.year ? `<span class="geo-pin-yr">${pt.year}</span>` : ''
    const lblHtml = showLabels.value ? `<span class="geo-pin-lbl">${escHtml(pt.name)}${yrBadge}</span>` : ''

    if (!isDimmed) latLngs.push(coords)

    const icon = L.divIcon({
      className: 'geo-pin-wrapper',
      html: `<div class="geo-pin${isAct ? ' is-active' : ''}${isDimmed ? ' is-dim' : ''}" style="--pin-color:${color}">
        <span class="geo-pin-dot"><span class="geo-pin-num">${idx + 1}</span></span>
        ${lblHtml}
      </div>`,
      iconSize: [0, 0],
      iconAnchor: [12, 12],
    })

    const marker = L.marker(coords, {
      icon,
      zIndexOffset: isAct ? 800 : isDimmed ? -200 : 100,
      title: `${pt.name} (${dimLabel(dimKey)})`,
    })
    marker.on('click', () => {
      activeRouteKey.value = ''
      selectedId.value = pt.id
      renderOverlays(false)
    })
    marker.addTo(overlayGroup!)
  })

  if (shouldFit && latLngs.length) {
    if (latLngs.length === 1) {
      mapInstance.setView(latLngs[0], 8, { animate: false })
    } else {
      mapInstance.fitBounds(L.latLngBounds(latLngs), { padding: [46, 46], maxZoom: 11, animate: false })
    }
  }
}

function toggleDimension(key: GeoDimension) {
  stopPlayback()
  playbackStep.value = -1
  if (enabledDimensions.value.includes(key)) {
    if (enabledDimensions.value.length > 1) {
      enabledDimensions.value = enabledDimensions.value.filter((k) => k !== key)
    }
  } else {
    enabledDimensions.value = [...enabledDimensions.value, key]
  }
  syncSelectionAndRender()
}

function toggleAllDimensions() {
  stopPlayback()
  playbackStep.value = -1
  enabledDimensions.value = [...ALL_DIM_KEYS]
  activeEra.value = 'all'
  activeFigure.value = ''
  syncSelectionAndRender()
}

function syncSelectionAndRender() {
  if (filteredPoints.value.length && !filteredPoints.value.some((p) => p.id === selectedId.value)) {
    selectedId.value = filteredPoints.value[0].id
  } else if (!filteredPoints.value.length) {
    selectedId.value = ''
  }
  if (activeRouteKey.value && !visibleRoutes.value.some((r) => routeKey(r) === activeRouteKey.value)) {
    activeRouteKey.value = ''
  }
  renderOverlays(true)
}

function setBasemap(kind: BasemapKind) {
  if (basemap.value === kind) return
  basemap.value = kind
  if (kind !== 'osm') tileWarning.value = ''
  applyTiles()
  renderOverlays(false)
}

function clearSelection() {
  activeRouteKey.value = ''
  selectedId.value = ''
  renderOverlays(false)
}

function showAllAndReset() {
  stopPlayback()
  playbackStep.value = -1
  activeRouteKey.value = ''
  renderOverlays(false)
  if (!mapInstance) return
  const coords = filteredPoints.value.map((p) => displayLatLng(p))
  if (coords.length === 1) {
    mapInstance.flyTo(coords[0], 8, { duration: 0.45 })
  } else if (coords.length > 1) {
    mapInstance.flyToBounds(L.latLngBounds(coords), { padding: [46, 46], maxZoom: 11, duration: 0.45 })
  }
}

function focusPoint(pt: GeoMapPoint) {
  stopPlayback()
  activeRouteKey.value = ''
  selectedId.value = pt.id
  renderOverlays(false)
  if (mapInstance) {
    const coords = displayLatLng(pt)
    const targetZoom = Math.max(mapInstance.getZoom(), 6)
    mapInstance.flyTo(coords, targetZoom, { duration: 0.45 })
  }
}

function focusRoute(rt: GeoMapRoute) {
  stopPlayback()
  playbackStep.value = -1
  activeRouteKey.value = routeKey(rt)
  selectedId.value = ''
  const pts = props.mapData.points || []
  const a = pts.find((p) => p.id === rt.from_id)
  const b = pts.find((p) => p.id === rt.to_id)
  renderOverlays(false)
  if (mapInstance && a && b) {
    mapInstance.flyToBounds(L.latLngBounds([displayLatLng(a), displayLatLng(b)]), {
      padding: [70, 70],
      maxZoom: 8,
      duration: 0.5,
    })
  }
}

function jumpToTimelineStep(idx: number) {
  const steps = timelineSteps.value
  if (!steps.length) return
  const clamped = ((idx % steps.length) + steps.length) % steps.length
  playbackStep.value = clamped
  const pt = steps[clamped].point
  selectedId.value = pt.id
  activeRouteKey.value = ''
  renderOverlays(false)
  if (mapInstance) {
    const coords = displayLatLng(pt)
    const targetZoom = Math.min(8, Math.max(4, mapInstance.getZoom()))
    mapInstance.flyTo(coords, targetZoom, { duration: 0.6 })
  }
}

function stepPlayback(delta: number) {
  stopPlayback()
  const next = playbackStep.value < 0 ? 0 : playbackStep.value + delta
  jumpToTimelineStep(next)
}

function stopPlayback() {
  isPlaying.value = false
  if (playTimer !== null) {
    window.clearInterval(playTimer)
    playTimer = null
  }
}

function togglePlayback() {
  if (isPlaying.value) {
    stopPlayback()
    return
  }
  const steps = timelineSteps.value
  if (!steps.length) return
  isPlaying.value = true
  const startIdx = playbackStep.value < 0 || playbackStep.value >= steps.length - 1 ? 0 : playbackStep.value + 1
  jumpToTimelineStep(startIdx)
  playTimer = window.setInterval(() => {
    if (playbackStep.value >= steps.length - 1) {
      stopPlayback()
      return
    }
    jumpToTimelineStep(playbackStep.value + 1)
  }, 2400)
}

function emitJumpObj(ev: { document_id?: string; page_index?: number; page_number?: number; block_id?: string }) {
  if (!ev.document_id) return
  emit('jump', {
    document_id: ev.document_id,
    page_index: ev.page_index ?? Math.max(0, (ev.page_number || 1) - 1),
    block_id: ev.block_id || '',
  })
}

function askAgentAboutPoint(pt: GeoMapPoint) {
  const dimName = dimLabel(pointDimension(pt))
  const figHint = pt.figures?.length ? `（关联人物/译者：${pt.figures.join('、')}）` : ''
  const timeHint = pt.time_label || (pt.year ? `${pt.year}年` : '')
  const q = `请结合知识库相关原文与翻译文献，深入考证地理节点「${pt.name}」（今${pt.modern_name}${timeHint ? `，${timeHint}` : ''}）${figHint}在【${dimName}】层面的具体文献依据、故事/母题演变细节及其文化传译意义。`
  emit('ask-agent', q)
}

function askAgentAboutRoute(rt: GeoMapRoute) {
  const srcName = pointName(rt.from_id)
  const tgtName = pointName(rt.to_id)
  const dimName = dimLabel(rt.route_type)
  const actorHint = rt.actor ? `（人物/译者：${rt.actor}）` : ''
  const workHint = rt.work ? `、文献《${rt.work}》` : ''
  const q = `请结合知识库全文与翻译文本，深入分析从「${srcName}」到「${tgtName}」的【${dimName}】路径（${rt.label}）${actorHint}${workHint}，梳理其真实发生时间、故事演绎或跨语种传译演变脉络并列明具体依据。`
  emit('ask-agent', q)
}

function updateViewportOri() {
  isPortraitViewport.value = window.innerHeight > window.innerWidth && window.innerWidth <= 900
  syncLeafletDraggingMode()
}

function syncLeafletDraggingMode() {
  if (!mapInstance) return
  if (isLandscapeView.value && isPortraitViewport.value) {
    mapInstance.dragging.disable()
  } else {
    mapInstance.dragging.enable()
  }
}

let mapTouchLastX = 0
let mapTouchLastY = 0
let mapTouchPanning = false
let mapPinchStartDist = 0
let mapPinchStartZoom = 4

function onMapTouchStart(ev: TouchEvent) {
  if (!(isLandscapeView.value && isPortraitViewport.value) || !mapInstance) return
  if (ev.touches.length === 1) {
    mapTouchPanning = true
    mapTouchLastX = ev.touches[0].clientX
    mapTouchLastY = ev.touches[0].clientY
  } else if (ev.touches.length === 2) {
    mapTouchPanning = false
    mapPinchStartDist = Math.hypot(
      ev.touches[0].clientX - ev.touches[1].clientX,
      ev.touches[0].clientY - ev.touches[1].clientY
    )
    mapPinchStartZoom = mapInstance.getZoom()
  }
}

function onMapTouchMove(ev: TouchEvent) {
  if (!(isLandscapeView.value && isPortraitViewport.value) || !mapInstance) return
  ev.preventDefault()
  if (ev.touches.length === 1 && mapTouchPanning) {
    const dx = ev.touches[0].clientX - mapTouchLastX
    const dy = ev.touches[0].clientY - mapTouchLastY
    mapTouchLastX = ev.touches[0].clientX
    mapTouchLastY = ev.touches[0].clientY
    // Compensate +90deg clockwise screen rotation on portrait mobile
    mapInstance.panBy([-dy, dx], { animate: false })
  } else if (ev.touches.length === 2 && mapPinchStartDist > 0) {
    const dist = Math.hypot(
      ev.touches[0].clientX - ev.touches[1].clientX,
      ev.touches[0].clientY - ev.touches[1].clientY
    )
    const ratio = dist / mapPinchStartDist
    const deltaZoom = Math.round(Math.log2(Math.max(0.25, ratio)))
    const nextZoom = Math.max(2, Math.min(18, mapPinchStartZoom + deltaZoom))
    if (nextZoom !== mapInstance.getZoom()) {
      mapInstance.setZoom(nextZoom)
    }
  }
}

function onMapTouchEnd(ev: TouchEvent) {
  if (ev.touches.length < 2) mapPinchStartDist = 0
  if (ev.touches.length === 0) mapTouchPanning = false
}

async function toggleFullscreen() {
  if (isFullscreen.value && isLandscapeView.value) {
    isLandscapeView.value = false
    cleanHud.value = false
  }
  isFullscreen.value = !isFullscreen.value
  if (!isFullscreen.value) {
    cleanHud.value = false
  }
  syncLeafletDraggingMode()
  await nextTick()
  window.setTimeout(() => {
    mapInstance?.invalidateSize()
    if (playbackStep.value < 0) showAllAndReset()
  }, 80)
}

async function toggleLandscapeView() {
  if (isLandscapeView.value) {
    isLandscapeView.value = false
    isFullscreen.value = false
    cleanHud.value = false
  } else {
    isLandscapeView.value = true
    isFullscreen.value = true
    cleanHud.value = true
    updateViewportOri()
  }
  syncLeafletDraggingMode()
  await nextTick()
  window.setTimeout(() => {
    mapInstance?.invalidateSize()
    if (playbackStep.value < 0) showAllAndReset()
  }, 110)
}

function initMap() {
  if (!mapElRef.value || mapInstance) return
  mapInstance = L.map(mapElRef.value, {
    center: [35.0, 105.0],
    zoom: 4,
    minZoom: 2,
    maxZoom: 18,
    zoomControl: true,
    attributionControl: true,
  })
  applyTiles()
  syncLeafletDraggingMode()
  renderOverlays(true)

  window.setTimeout(() => mapInstance?.invalidateSize(), 120)
  window.setTimeout(() => mapInstance?.invalidateSize(), 360)

  if (typeof ResizeObserver !== 'undefined') {
    resizeObs = new ResizeObserver(() => {
      mapInstance?.invalidateSize()
    })
    resizeObs.observe(mapElRef.value)
  }
}

watch([activeFigure, activeEra], () => {
  stopPlayback()
  playbackStep.value = -1
  syncSelectionAndRender()
})

watch([showRoutes, showLabels], () => {
  renderOverlays(false)
})

watch(
  () => props.mapData,
  async () => {
    stopPlayback()
    playbackStep.value = -1
    enabledDimensions.value = [...ALL_DIM_KEYS]
    activeEra.value = 'all'
    activeFigure.value = ''
    activeRouteKey.value = ''
    selectedId.value = window.innerWidth <= 768 ? '' : props.mapData.points?.[0]?.id || ''
    await nextTick()
    if (!mapInstance) initMap()
    else renderOverlays(true)
  },
  { deep: true }
)

onMounted(async () => {
  selectedId.value = window.innerWidth <= 768 ? '' : props.mapData.points?.[0]?.id || ''
  updateViewportOri()
  window.addEventListener('resize', updateViewportOri)
  await nextTick()
  initMap()
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', updateViewportOri)
  stopPlayback()
  resizeObs?.disconnect()
  resizeObs = null
  if (mapInstance) {
    mapInstance.remove()
    mapInstance = null
  }
})
</script>

<style scoped>
.geo-card {
  margin-top: 10px;
  background: #ffffff;
  border: 1px solid #dbe4f3;
  border-radius: 12px;
  overflow: hidden;
  box-shadow: 0 2px 10px rgba(30, 58, 138, 0.05);
}

.geo-card.fullscreen {
  position: fixed;
  inset: 14px;
  z-index: 260;
  margin: 0;
  display: flex;
  flex-direction: column;
  box-shadow: 0 24px 60px rgba(15, 23, 42, 0.35);
}

.geo-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  padding: 9px 12px;
  background: linear-gradient(90deg, #eff6ff 0%, #f8fafc 100%);
  border-bottom: 1px solid #e2e8f0;
}

.geo-title-wrap {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex-wrap: wrap;
}

.geo-badge {
  font-size: 11px;
  font-weight: 700;
  color: #1d4ed8;
  background: #dbeafe;
  padding: 2px 8px;
  border-radius: 999px;
  white-space: nowrap;
}

.geo-title {
  font-size: 13.5px;
  color: #0f172a;
}

.geo-counts {
  font-size: 11.5px;
  color: #64748b;
}

.geo-tools {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.layer-switch {
  display: inline-flex;
  background: #e2e8f0;
  border-radius: 7px;
  padding: 2px;
  gap: 2px;
}

.layer-btn {
  height: 24px;
  padding: 0 8px;
  font-size: 11.5px;
  font-weight: 600;
  color: #475569;
  border-radius: 5px;
  transition: all 0.15s;
}

.layer-btn.on {
  background: #ffffff;
  color: #1d4ed8;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.12);
}

.geo-btn {
  height: 26px;
  padding: 0 9px;
  font-size: 11.5px;
  font-weight: 600;
  color: #334155;
  background: #ffffff;
  border: 1px solid #cbd5e1;
  border-radius: 7px;
}

.geo-btn:hover {
  border-color: #2563eb;
  color: #1d4ed8;
}

.geo-filter-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  padding: 7px 12px;
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
}

.dh-layers-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
}

.filter-grp-lbl {
  font-size: 11.5px;
  color: #64748b;
  font-weight: 600;
}

.dh-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 24px;
  padding: 0 9px;
  border-radius: 999px;
  font-size: 11.5px;
  color: #64748b;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  opacity: 0.72;
  transition: all 0.15s ease;
}

.dh-chip.on {
  opacity: 1;
  font-weight: 600;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.08);
}

.dh-chip.all.on {
  background: #eff6ff;
  border-color: #2563eb;
  color: #1d4ed8;
}

.dh-chip em {
  font-style: normal;
  font-size: 10.5px;
  opacity: 0.8;
}

.st-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.dh-controls-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.toggle-chk {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11.5px;
  color: #334155;
  cursor: pointer;
  user-select: none;
}

.toggle-chk input {
  accent-color: #2563eb;
}

.fig-select {
  height: 25px;
  padding: 0 8px;
  border-radius: 6px;
  border: 1px solid #cbd5e1;
  background: #ffffff;
  font-size: 11.5px;
  color: #334155;
  max-width: 155px;
}

.geo-canvas-wrap {
  position: relative;
  width: 100%;
  height: 400px;
  background: #e2e8f0;
}

.geo-card.tall .geo-canvas-wrap {
  height: 480px;
}

.geo-card.fullscreen .geo-canvas-wrap {
  flex: 1 1 auto;
  height: auto;
  min-height: 360px;
}

.geo-leaflet {
  width: 100%;
  height: 100%;
  z-index: 1;
}

.tile-warn-pill {
  position: absolute;
  top: 10px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 420;
  background: rgba(15, 23, 42, 0.82);
  color: #f8fafc;
  font-size: 11.5px;
  padding: 4px 12px;
  border-radius: 999px;
  pointer-events: none;
}

.geo-focus-card {
  position: absolute;
  right: 12px;
  bottom: 12px;
  z-index: 430;
  width: min(370px, calc(100% - 24px));
  max-height: calc(100% - 24px);
  overflow-y: auto;
  background: rgba(255, 255, 255, 0.97);
  backdrop-filter: blur(10px);
  border: 1px solid #cbd5e1;
  border-radius: 10px;
  padding: 11px 13px;
  box-shadow: 0 10px 28px rgba(15, 23, 42, 0.2);
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.focus-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.focus-name-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
  min-width: 0;
}

.focus-num {
  min-width: 20px;
  height: 20px;
  padding: 0 5px;
  border-radius: 999px;
  color: #ffffff;
  font-size: 10.5px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.focus-name {
  font-size: 13.5px;
  color: #0f172a;
}

.focus-modern {
  font-size: 12px;
  color: #2563eb;
  font-weight: 500;
}

.focus-close {
  color: #94a3b8;
  font-size: 13px;
  line-height: 1;
  padding: 2px;
}

.focus-close:hover {
  color: #334155;
}

.focus-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
  font-size: 11px;
}

.stage-tag,
.time-pill,
.conf-pill,
.src-pill {
  padding: 1px 7px;
  border-radius: 4px;
  font-weight: 600;
}

.time-pill {
  background: #fef3c7;
  color: #92400e;
}

.conf-pill.direct {
  background: #dcfce7;
  color: #15803d;
}

.conf-pill.ctx {
  background: #f1f5f9;
  color: #475569;
}

.src-pill.auth {
  background: #ecfdf5;
  color: #047857;
}

.src-pill.osm {
  background: #dbeafe;
  color: #1d4ed8;
}

.src-pill.est {
  background: #fef3c7;
  color: #b45309;
}

.focus-figures {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  font-size: 11.5px;
}

.fig-tag-lbl {
  color: #64748b;
}

.fig-chip {
  background: #f1f5f9;
  color: #1e293b;
  padding: 1px 6px;
  border-radius: 4px;
  font-weight: 500;
}

.focus-interp-title {
  margin: 0;
  font-size: 12px;
  font-weight: 600;
  color: #0f172a;
}

.focus-ctx {
  margin: 0;
  font-size: 11.8px;
  line-height: 1.52;
  color: #334155;
  background: #f8fafc;
  padding: 6px 8px;
  border-radius: 6px;
  border-left: 2.5px solid #2563eb;
}

.focus-work-line {
  font-size: 11.5px;
  color: #475569;
  font-weight: 500;
}

.focus-coord-line {
  display: flex;
  justify-content: space-between;
  font-size: 10.8px;
  color: #64748b;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}

.related-routes-mini {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.rr-lbl {
  font-size: 11px;
  color: #64748b;
  font-weight: 600;
}

.rr-pill {
  text-align: left;
  font-size: 11px;
  color: #1d4ed8;
  background: #eff6ff;
  border: 1px solid #dbeafe;
  border-radius: 5px;
  padding: 3px 7px;
}

.rr-pill:hover {
  border-color: #2563eb;
}

.evidences-box {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-top: 6px;
  border-top: 1px dashed #cbd5e1;
}

.ev-box-head {
  font-size: 11px;
  font-weight: 700;
  color: #475569;
}

.ev-item {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  padding: 6px 8px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.ev-item-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.cite-doc {
  font-size: 11px;
  color: #1e293b;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ev-zh {
  margin: 0;
  font-size: 11.2px;
  line-height: 1.45;
  color: #334155;
}

.ev-orig {
  margin: 0;
  font-size: 10.5px;
  line-height: 1.4;
  color: #64748b;
  border-top: 1px dotted #e2e8f0;
  padding-top: 3px;
}

.jump-btn {
  padding: 2px 7px;
  border-radius: 5px;
  font-size: 10.8px;
  font-weight: 600;
  background: #2563eb;
  color: #ffffff;
  flex-shrink: 0;
}

.jump-btn:hover {
  background: #1d4ed8;
}

.focus-actions {
  display: flex;
  padding-top: 2px;
}

.agent-ask-btn {
  width: 100%;
  height: 28px;
  border-radius: 7px;
  background: linear-gradient(90deg, #1d4ed8, #4f46e5);
  color: #ffffff;
  font-size: 11.5px;
  font-weight: 600;
  cursor: pointer;
}

.agent-ask-btn:hover {
  filter: brightness(1.06);
}

.playback-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding: 8px 12px;
  background: #f1f5f9;
  border-top: 1px solid #e2e8f0;
}

.pb-controls {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}

.pb-btn {
  height: 25px;
  padding: 0 9px;
  border-radius: 6px;
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #334155;
  font-size: 11.5px;
  font-weight: 600;
}

.pb-btn.primary {
  background: #2563eb;
  border-color: #2563eb;
  color: #ffffff;
}

.pb-track {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 1 1 280px;
  overflow-x: auto;
  padding: 2px 0;
}

.pb-node {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 8px 3px 4px;
  border-radius: 999px;
  background: #ffffff;
  border: 1px solid #cbd5e1;
  font-size: 11px;
  white-space: nowrap;
  opacity: 0.78;
}

.pb-node.visited {
  opacity: 1;
  border-color: #93c5fd;
  background: #eff6ff;
}

.pb-node.active {
  opacity: 1;
  border-color: #1d4ed8;
  box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.2);
}

.pb-dot {
  width: 17px;
  height: 17px;
  border-radius: 50%;
  color: #ffffff;
  font-size: 10px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.pb-lbl {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.pb-lbl em {
  font-style: normal;
  color: #92400e;
  font-size: 10.5px;
}

.pb-lbl strong {
  color: #0f172a;
}

.routes-strip {
  padding: 8px 12px;
  background: #fafcff;
  border-top: 1px solid #e2e8f0;
}

.routes-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
  font-size: 11.8px;
  color: #1e293b;
}

.routes-tip {
  font-size: 11px;
  color: #64748b;
}

.routes-list {
  display: flex;
  gap: 8px;
  overflow-x: auto;
  padding-bottom: 4px;
}

.route-card {
  flex: 0 0 auto;
  min-width: 235px;
  max-width: 300px;
  text-align: left;
  padding: 7px 10px;
  border-radius: 8px;
  border: 1px solid #dbe4f3;
  background: #ffffff;
  transition: all 0.15s;
}

.route-card:hover,
.route-card.active {
  border-color: #2563eb;
  background: #eff6ff;
}

.rc-top {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-bottom: 3px;
}

.rc-order {
  font-size: 10px;
  font-weight: 700;
  color: #ffffff;
  padding: 1px 5px;
  border-radius: 4px;
}

.rc-path {
  font-size: 12px;
  font-weight: 700;
  color: #0f172a;
}

.rc-dim-pill {
  font-size: 10px;
  font-weight: 600;
  padding: 1px 5px;
  border-radius: 4px;
}

.rc-time {
  margin-left: auto;
  font-size: 10.5px;
  color: #92400e;
  font-weight: 600;
}

.rc-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 11px;
  color: #475569;
}

.rc-rel {
  color: #1d4ed8;
  font-weight: 600;
}

.rc-work {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 170px;
}

.geo-summary {
  padding: 7px 12px;
  font-size: 12px;
  line-height: 1.5;
  color: #475569;
  background: #f8fafc;
  border-top: 1px solid #f1f5f9;
}

.geo-places-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 8px 12px 10px;
  background: #ffffff;
  border-top: 1px solid #e2e8f0;
}

.place-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 9px 3px 4px;
  border-radius: 999px;
  border: 1px solid #e2e8f0;
  background: #f8fafc;
  font-size: 11.5px;
  color: #334155;
}

.place-chip:hover {
  border-color: #93c5fd;
  background: #f0f7ff;
}

.place-chip.active {
  background: #eff6ff;
  border-color: #2563eb;
  color: #1d4ed8;
}

.chip-idx {
  width: 17px;
  height: 17px;
  border-radius: 50%;
  background: #e2e8f0;
  color: #334155;
  font-size: 10.5px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.place-chip.active .chip-idx {
  color: #ffffff;
}

.chip-dim {
  font-size: 10px;
  font-weight: 700;
}

.chip-yr {
  font-size: 10.5px;
  color: #92400e;
  font-weight: 600;
}

/* Global un-scoped Leaflet styling */
:deep(.leaflet-tile) {
  max-width: none !important;
  max-height: none !important;
}

:deep(.geo-pin-wrapper),
:deep(.geo-arc-badge-wrap) {
  background: transparent;
  border: none;
}

:deep(.geo-pin) {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  transform: translate(-4px, -4px);
  cursor: pointer;
  white-space: nowrap;
  transition: opacity 0.2s ease;
}

:deep(.geo-pin.is-dim) {
  opacity: 0.3;
}

:deep(.geo-pin-dot) {
  width: 22px;
  height: 22px;
  border-radius: 50% 50% 50% 0;
  transform: rotate(-45deg);
  background: var(--pin-color, #dc2626);
  border: 2px solid #ffffff;
  color: #ffffff;
  font-size: 10.5px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 3px 8px rgba(15, 23, 42, 0.35);
}

:deep(.geo-pin-num) {
  display: inline-block;
  transform: rotate(45deg);
}

:deep(.geo-pin.is-active .geo-pin-dot) {
  transform: rotate(-45deg) scale(1.22);
  box-shadow: 0 0 0 4px rgba(37, 99, 235, 0.28), 0 4px 12px rgba(15, 23, 42, 0.4);
}

:deep(.geo-pin-lbl) {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  background: rgba(255, 255, 255, 0.94);
  color: #0f172a;
  border: 1px solid #cbd5e1;
  border-radius: 5px;
  padding: 1px 6px;
  font-size: 11.5px;
  font-weight: 600;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.14);
}

:deep(.geo-pin-yr) {
  font-size: 10px;
  color: #92400e;
  background: #fef3c7;
  padding: 0 4px;
  border-radius: 3px;
}

:deep(.geo-pin.is-active .geo-pin-lbl) {
  background: #0f172a;
  color: #ffffff;
  border-color: #0f172a;
}

:deep(.geo-arc-arrow) {
  width: 16px;
  height: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  color: var(--arc-color, #2563eb);
  text-shadow: 0 0 3px #ffffff, 0 0 5px #ffffff;
}

:deep(.geo-arc-flow) {
  animation: geoDashFlow 2.2s linear infinite;
}

@keyframes geoDashFlow {
  to {
    stroke-dashoffset: -28;
  }
}

.mobile-only-btn {
  display: none;
}

.geo-btn-land {
  background: #eff6ff;
  border-color: #93c5fd;
  color: #1d4ed8;
}

.geo-btn.on {
  background: #2563eb;
  border-color: #2563eb;
  color: #ffffff;
}

.geo-card.clean-mode .geo-filter-bar,
.geo-card.clean-mode .playback-bar,
.geo-card.clean-mode .routes-strip,
.geo-card.clean-mode .geo-summary,
.geo-card.clean-mode .geo-places-bar {
  display: none !important;
}

@media (max-width: 768px) {
  .mobile-only-btn {
    display: inline-flex;
  }
  .geo-card.fullscreen {
    inset: 0;
    border-radius: 0;
    border: none;
    z-index: 320;
  }
  .geo-head {
    padding: 8px 10px;
    gap: 6px;
  }
  .geo-tools {
    width: 100%;
    flex-wrap: nowrap;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    scrollbar-width: none;
    padding-bottom: 2px;
  }
  .geo-tools::-webkit-scrollbar,
  .dh-layers-row::-webkit-scrollbar,
  .geo-places-bar::-webkit-scrollbar {
    display: none;
  }
  .layer-switch,
  .geo-btn {
    flex-shrink: 0;
  }
  .geo-filter-bar.mob-collapsed {
    display: none;
  }
  .geo-filter-bar {
    padding: 7px 10px;
    gap: 6px;
  }
  .dh-layers-row {
    width: 100%;
    flex-wrap: nowrap;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
  }
  .dh-chip,
  .filter-grp-lbl {
    flex-shrink: 0;
  }
  .dh-controls-row {
    width: 100%;
    gap: 6px;
  }
  .fig-select {
    flex: 1 1 calc(50% - 4px);
    max-width: none;
  }
  .geo-canvas-wrap,
  .geo-card.tall .geo-canvas-wrap {
    height: auto;
  }
  .geo-leaflet {
    height: 300px;
  }
  .geo-card.tall .geo-leaflet {
    height: 340px;
  }
  .geo-card.fullscreen:not(.landscape-rotated) .geo-canvas-wrap {
    flex: 1 1 auto;
    min-height: 0;
    position: relative;
  }
  .geo-card.fullscreen:not(.landscape-rotated) .geo-leaflet {
    height: 100%;
  }
  /* Inline portrait mobile: place detail inspector below the map canvas (never hides the map) */
  .geo-focus-card {
    position: static;
    width: 100%;
    max-height: 290px;
    border-radius: 0;
    border: none;
    border-top: 1px solid #cbd5e1;
    box-shadow: none;
  }
  /* Fullscreen mobile: clean compact bottom sheet */
  .geo-card.fullscreen .geo-focus-card {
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
  .geo-places-bar {
    flex-wrap: nowrap;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    padding: 8px 10px;
  }
  .place-chip {
    flex-shrink: 0;
  }
  .routes-head {
    flex-direction: column;
    align-items: flex-start;
    gap: 2px;
  }
  .playback-bar {
    padding: 7px 10px;
    gap: 6px;
  }
}

.geo-card.fullscreen.landscape-rotated {
  position: fixed;
  inset: auto;
  right: auto;
  bottom: auto;
  top: 50%;
  left: 50%;
  width: 100dvh;
  height: 100dvw;
  transform: translate(-50%, -50%) rotate(90deg);
  z-index: 330;
  border-radius: 0;
  border: none;
  margin: 0;
}

.geo-card.fullscreen.landscape-rotated .geo-head {
  padding: 6px 12px;
  flex-wrap: nowrap;
}

.geo-card.fullscreen.landscape-rotated .geo-tools {
  width: auto;
  flex-wrap: nowrap;
}

.geo-card.fullscreen.landscape-rotated .geo-counts {
  display: none;
}

.geo-card.fullscreen.landscape-rotated .geo-canvas-wrap {
  flex: 1 1 auto;
  min-height: 0;
  height: auto !important;
}

.geo-card.fullscreen.landscape-rotated .geo-leaflet {
  height: 100% !important;
}
</style>
