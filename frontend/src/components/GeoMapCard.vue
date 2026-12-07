<template>
  <div class="geo-card" :class="{ fullscreen: isFullscreen, tall: tall }">
    <!-- Header Bar -->
    <div class="geo-head">
      <div class="geo-title-wrap">
        <span class="geo-badge">时空传播地图</span>
        <strong class="geo-title">{{ mapData.title || '文献时空文化传播地图' }}</strong>
        <span class="geo-counts">
          {{ filteredPoints.length }}/{{ mapData.points.length }} 坐标
          <template v-if="orderedRoutes.length"> · {{ orderedRoutes.length }} 条传播路径</template>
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

        <button type="button" class="geo-btn" title="适应全部坐标" @click="showAllAndReset">总览</button>
        <button type="button" class="geo-btn" @click="toggleFullscreen">
          {{ isFullscreen ? '还原' : '全屏' }}
        </button>
      </div>
    </div>

    <!-- Stage & Figure Filter Strip -->
    <div class="geo-filter-bar">
      <div class="stage-pills">
        <button
          type="button"
          class="stage-pill"
          :class="{ on: activeStage === '' }"
          @click="setStageFilter('')"
        >
          全部阶段
        </button>
        <button
          v-for="st in availableStages"
          :key="st.key"
          type="button"
          class="stage-pill"
          :class="{ on: activeStage === st.key }"
          @click="setStageFilter(activeStage === st.key ? '' : st.key)"
        >
          <i class="st-dot" :style="{ background: st.color }" />
          {{ st.label }} ({{ st.count }})
        </button>
      </div>

      <div v-if="allFigures.length" class="figure-filter">
        <span class="fig-lbl">人物筛选：</span>
        <select v-model="activeFigure" class="fig-select" aria-label="按人物筛选节点">
          <option value="">全部相关人物 ({{ allFigures.length }})</option>
          <option v-for="fg in allFigures" :key="fg" :value="fg">{{ fg }}</option>
        </select>
      </div>
    </div>

    <!-- Interactive Map Viewport -->
    <div class="geo-canvas-wrap">
      <div ref="mapElRef" class="geo-leaflet" />

      <div v-if="tileWarning" class="tile-warn-pill">
        {{ tileWarning }}
      </div>

      <!-- Legend Overlay (top-left inside canvas) -->
      <div class="map-legend-chip">
        <span><i style="background: #dc2626" /> 原典发源</span>
        <span><i style="background: #2563eb" /> 译介传播</span>
        <span><i style="background: #7c3aed" /> 文化流播</span>
        <span><i style="background: #059669" /> 文献记述</span>
      </div>

      <!-- Selected Point Rich Spatio-Temporal Detail Card -->
      <div v-if="selectedPoint" class="geo-focus-card">
        <div class="focus-top">
          <div class="focus-name-row">
            <span class="focus-num" :style="{ background: stageColor(selectedPoint.stage_type) }">
              {{ selectedIndex + 1 }}
            </span>
            <strong class="focus-name">{{ selectedPoint.name }}</strong>
            <span v-if="selectedPoint.modern_name && selectedPoint.modern_name !== selectedPoint.name" class="focus-modern">
              → {{ selectedPoint.modern_name }}
            </span>
          </div>
          <button type="button" class="focus-close" title="关闭详情" @click="selectedId = ''">✕</button>
        </div>

        <div class="focus-meta">
          <span class="stage-tag" :style="{ background: stageTint(selectedPoint.stage_type), color: stageColor(selectedPoint.stage_type) }">
            {{ stageLabel(selectedPoint.stage_type) }}
          </span>
          <span v-if="selectedPoint.time_label || selectedPoint.year" class="time-pill">
            🕒 {{ selectedPoint.time_label || `${selectedPoint.year}年` }}
          </span>
          <span class="src-pill" :class="sourceClass(selectedPoint.source)">{{ selectedPoint.source || '权威地理库' }}</span>
        </div>

        <div v-if="selectedPoint.figures?.length" class="focus-figures">
          <span class="fig-tag-lbl">人物：</span>
          <span v-for="fg in selectedPoint.figures" :key="fg" class="fig-chip">{{ fg }}</span>
        </div>

        <p v-if="selectedPoint.event_summary || selectedPoint.context" class="focus-ctx">
          {{ selectedPoint.event_summary || selectedPoint.context }}
        </p>

        <div class="focus-coord-line">
          <span>{{ formatLatLng(selectedPoint.lat, selectedPoint.lng) }}</span>
          <span v-if="selectedPoint.country">{{ selectedPoint.country }}</span>
        </div>

        <div v-if="selectedPoint.document_id" class="focus-cite">
          <span class="cite-doc" :title="selectedPoint.filename">
            《{{ selectedPoint.filename }}》 第 {{ selectedPoint.page_number || 1 }} 页
          </span>
          <button type="button" class="jump-btn" @click="emitJump(selectedPoint)">
            定位原文 ↗
          </button>
        </div>
      </div>
    </div>

    <!-- Timeline & Cultural Dissemination Playback Controller -->
    <div v-if="timelineSteps.length >= 2" class="playback-bar">
      <div class="pb-controls">
        <button type="button" class="pb-btn primary" @click="togglePlayback">
          {{ isPlaying ? '⏸ 暂停传播' : '▶ 播放传播过程' }}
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
          <span class="pb-dot" :style="{ background: stageColor(st.point.stage_type) }">{{ sIdx + 1 }}</span>
          <span class="pb-lbl">
            <em v-if="st.timeLabel">{{ st.timeLabel }}</em>
            <strong>{{ st.point.name }}</strong>
          </span>
        </button>
      </div>
    </div>

    <!-- Active Route Cards (Shows Propagation Details Clearly) -->
    <div v-if="visibleRoutes.length" class="routes-strip">
      <div class="routes-head">
        <strong>文化与译介传播路径（{{ visibleRoutes.length }} 条）</strong>
        <span class="routes-tip">点击路径卡片聚焦起点与终点流向</span>
      </div>
      <div class="routes-list">
        <button
          v-for="(rt, rIdx) in visibleRoutes"
          :key="`${rt.from_id}-${rt.to_id}-${rIdx}`"
          type="button"
          class="route-card"
          :class="{ active: activeRouteKey === `${rt.from_id}-${rt.to_id}` }"
          @click="focusRoute(rt)"
        >
          <div class="rc-top">
            <span class="rc-order">#{{ rt.order || rIdx + 1 }}</span>
            <span class="rc-path">
              {{ pointName(rt.from_id) }} → {{ pointName(rt.to_id) }}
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
        :class="{ active: selectedId === pt.id }"
        @click="focusPoint(pt)"
      >
        <span class="chip-idx" :style="{ background: selectedId === pt.id ? stageColor(pt.stage_type) : undefined }">
          {{ idx + 1 }}
        </span>
        <span class="chip-name">{{ pt.name }}</span>
        <span v-if="pt.year || pt.time_label" class="chip-yr">{{ pt.year || pt.time_label }}</span>
        <span v-if="pt.figures?.length" class="chip-fig">· {{ pt.figures[0] }}</span>
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import type { GeoMapData, GeoMapPoint, GeoMapRoute } from '@/types/ocr'
import { formatLatLng, wgs84ToGcj02 } from '@/utils/geoTransform'

type BasemapKind = 'amap_vec' | 'amap_sat' | 'osm'

const STAGE_META: Record<string, { label: string; color: string; tint: string }> = {
  origin: { label: '原典发源', color: '#dc2626', tint: '#fee2e2' },
  translation: { label: '译介传播', color: '#2563eb', tint: '#dbeafe' },
  diffusion: { label: '文化流播', color: '#7c3aed', tint: '#ede9fe' },
  mention: { label: '文献记述', color: '#059669', tint: '#d1fae5' },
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
}>()

const mapElRef = ref<HTMLElement | null>(null)
const basemap = ref<BasemapKind>('amap_vec')
const isFullscreen = ref(false)
const selectedId = ref('')
const activeStage = ref('')
const activeFigure = ref('')
const activeRouteKey = ref('')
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

function stageLabel(st?: string): string {
  return (STAGE_META[st || 'mention'] || STAGE_META.mention).label
}
function stageColor(st?: string): string {
  return (STAGE_META[st || 'mention'] || STAGE_META.mention).color
}
function stageTint(st?: string): string {
  return (STAGE_META[st || 'mention'] || STAGE_META.mention).tint
}

const allFigures = computed(() => {
  const set = new Set<string>(props.mapData.key_figures || [])
  for (const p of props.mapData.points || []) {
    for (const fg of p.figures || []) set.add(fg)
  }
  return Array.from(set)
})

const availableStages = computed(() => {
  const counts: Record<string, number> = {}
  for (const p of props.mapData.points || []) {
    const key = STAGE_META[p.stage_type || 'mention'] ? (p.stage_type || 'mention') : 'mention'
    counts[key] = (counts[key] || 0) + 1
  }
  return Object.entries(STAGE_META)
    .filter(([k]) => (counts[k] || 0) > 0)
    .map(([k, meta]) => ({ key: k, label: meta.label, color: meta.color, count: counts[k] }))
})

const filteredPoints = computed(() => {
  return (props.mapData.points || []).filter((p) => {
    const st = STAGE_META[p.stage_type || 'mention'] ? (p.stage_type || 'mention') : 'mention'
    if (activeStage.value && st !== activeStage.value) return false
    if (activeFigure.value && !(p.figures || []).includes(activeFigure.value)) return false
    return true
  })
})

const orderedRoutes = computed(() => {
  return [...(props.mapData.routes || [])].sort((a, b) => (a.order || 999) - (b.order || 999))
})

const visibleRoutes = computed(() => {
  const allowedIds = new Set(filteredPoints.value.map((p) => p.id))
  const list = orderedRoutes.value.filter((r) => allowedIds.has(r.from_id) && allowedIds.has(r.to_id))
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
    // AutoNavi vector tiles only serve non-empty tiles at z >= 3; minNativeZoom=3 ensures z=2 scales z=3 cleanly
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

  // Esri ArcGIS World Street Map works reliably in both mainland China and overseas networks (WGS-84)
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

  // 1. Draw directional curved routes underneath pins
  visibleRoutes.value.forEach((rt, rIdx) => {
    const a = posMap.get(rt.from_id)
    const b = posMap.get(rt.to_id)
    if (!a || !b) return
    const isRouteFocus = activeRouteKey.value === `${rt.from_id}-${rt.to_id}`
    const routeColor = rt.route_type === 'translation' ? '#2563eb' : rt.route_type === 'narrative' ? '#059669' : '#7c3aed'
    const arcPts = buildCurvedArc(a, b, rIdx % 2 === 0 ? 1 : -1)

    // Soft halo under arc
    L.polyline(arcPts, {
      color: '#ffffff',
      weight: isRouteFocus ? 6 : 4,
      opacity: 0.65,
    }).addTo(overlayGroup!)

    // Animated dashed directional arc
    const line = L.polyline(arcPts, {
      color: routeColor,
      weight: isRouteFocus ? 3.4 : 2.4,
      opacity: isRouteFocus ? 0.98 : 0.84,
      dashArray: '8 6',
      className: 'geo-arc-flow',
    })
    const tipParts = [
      `#${rt.order || rIdx + 1} ${pointName(rt.from_id)} → ${pointName(rt.to_id)}`,
      rt.time_label ? `时间：${rt.time_label}` : '',
      rt.label,
      rt.actor ? `人物/译者：${rt.actor}` : '',
    ].filter(Boolean)
    line.bindTooltip(escHtml(tipParts.join(' | ')), { sticky: true, direction: 'top' })
    line.on('click', () => focusRoute(rt))
    line.addTo(overlayGroup!)

    // Directional arrow + order badge along the curve midpoint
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

  // 2. Draw stage-colored numbered pins with optional year pill
  pts.forEach((pt, idx) => {
    const coords = posMap.get(pt.id)!
    const isAct = selectedId.value === pt.id
    const isDimmed = visitedSet !== null && !visitedSet.has(pt.id)
    const color = stageColor(pt.stage_type)
    const yrBadge = pt.year ? `<span class="geo-pin-yr">${pt.year}</span>` : ''

    if (!isDimmed) latLngs.push(coords)

    const icon = L.divIcon({
      className: 'geo-pin-wrapper',
      html: `<div class="geo-pin${isAct ? ' is-active' : ''}${isDimmed ? ' is-dim' : ''}" style="--pin-color:${color}">
        <span class="geo-pin-dot"><span class="geo-pin-num">${idx + 1}</span></span>
        <span class="geo-pin-lbl">${escHtml(pt.name)}${yrBadge}</span>
      </div>`,
      iconSize: [0, 0],
      iconAnchor: [12, 12],
    })

    const marker = L.marker(coords, {
      icon,
      zIndexOffset: isAct ? 800 : isDimmed ? -200 : 100,
      title: `${pt.name} (${pt.modern_name})`,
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

function setBasemap(kind: BasemapKind) {
  if (basemap.value === kind) return
  basemap.value = kind
  if (kind !== 'osm') tileWarning.value = ''
  applyTiles()
  renderOverlays(false)
}

function setStageFilter(stage: string) {
  stopPlayback()
  playbackStep.value = -1
  activeStage.value = stage
  if (filteredPoints.value.length && !filteredPoints.value.some((p) => p.id === selectedId.value)) {
    selectedId.value = filteredPoints.value[0].id
  }
  renderOverlays(true)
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
  activeRouteKey.value = `${rt.from_id}-${rt.to_id}`
  const pts = props.mapData.points || []
  const a = pts.find((p) => p.id === rt.from_id)
  const b = pts.find((p) => p.id === rt.to_id)
  if (b) selectedId.value = b.id
  renderOverlays(false)
  if (mapInstance && a && b) {
    mapInstance.flyToBounds(L.latLngBounds([displayLatLng(a), displayLatLng(b)]), {
      padding: [65, 65],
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

function emitJump(pt: GeoMapPoint) {
  if (!pt.document_id) return
  emit('jump', {
    document_id: pt.document_id,
    page_index: pt.page_index ?? Math.max(0, (pt.page_number || 1) - 1),
    block_id: pt.block_id || '',
  })
}

async function toggleFullscreen() {
  isFullscreen.value = !isFullscreen.value
  await nextTick()
  window.setTimeout(() => {
    mapInstance?.invalidateSize()
    if (playbackStep.value < 0) showAllAndReset()
  }, 60)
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

watch(activeFigure, () => {
  stopPlayback()
  playbackStep.value = -1
  if (filteredPoints.value.length && !filteredPoints.value.some((p) => p.id === selectedId.value)) {
    selectedId.value = filteredPoints.value[0].id
  }
  renderOverlays(true)
})

watch(
  () => props.mapData,
  async () => {
    stopPlayback()
    playbackStep.value = -1
    activeStage.value = ''
    activeFigure.value = ''
    activeRouteKey.value = ''
    selectedId.value = props.mapData.points?.[0]?.id || ''
    await nextTick()
    if (!mapInstance) initMap()
    else renderOverlays(true)
  },
  { deep: true }
)

onMounted(async () => {
  selectedId.value = props.mapData.points?.[0]?.id || ''
  await nextTick()
  initMap()
})

onBeforeUnmount(() => {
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

.stage-pills {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
}

.stage-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 24px;
  padding: 0 9px;
  border-radius: 999px;
  font-size: 11.5px;
  color: #475569;
  background: #ffffff;
  border: 1px solid #e2e8f0;
}

.stage-pill.on {
  background: #eff6ff;
  border-color: #2563eb;
  color: #1d4ed8;
  font-weight: 600;
}

.st-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.figure-filter {
  display: flex;
  align-items: center;
  gap: 5px;
}

.fig-lbl {
  font-size: 11.5px;
  color: #64748b;
}

.fig-select {
  height: 25px;
  padding: 0 8px;
  border-radius: 6px;
  border: 1px solid #cbd5e1;
  background: #ffffff;
  font-size: 11.5px;
  color: #334155;
  max-width: 170px;
}

.geo-canvas-wrap {
  position: relative;
  width: 100%;
  height: 380px;
  background: #e2e8f0;
}

.geo-card.tall .geo-canvas-wrap {
  height: 460px;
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

.map-legend-chip {
  position: absolute;
  left: 52px;
  top: 10px;
  z-index: 410;
  display: inline-flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.92);
  border: 1px solid #cbd5e1;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.1);
  font-size: 11px;
  color: #334155;
  pointer-events: none;
}

.map-legend-chip span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.map-legend-chip i {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  display: inline-block;
}

.geo-focus-card {
  position: absolute;
  right: 12px;
  bottom: 12px;
  z-index: 430;
  width: min(340px, calc(100% - 24px));
  background: rgba(255, 255, 255, 0.96);
  backdrop-filter: blur(8px);
  border: 1px solid #cbd5e1;
  border-radius: 10px;
  padding: 10px 12px;
  box-shadow: 0 10px 26px rgba(15, 23, 42, 0.18);
  display: flex;
  flex-direction: column;
  gap: 6px;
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
  width: 19px;
  height: 19px;
  border-radius: 50%;
  color: #ffffff;
  font-size: 11px;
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

.stage-tag {
  padding: 1px 7px;
  border-radius: 4px;
  font-weight: 600;
}

.time-pill {
  padding: 1px 7px;
  border-radius: 4px;
  background: #fef3c7;
  color: #92400e;
  font-weight: 600;
}

.src-pill {
  padding: 1px 6px;
  border-radius: 4px;
  font-weight: 600;
}

.src-pill.auth {
  background: #dcfce7;
  color: #15803d;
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

.focus-ctx {
  margin: 0;
  font-size: 12px;
  line-height: 1.5;
  color: #334155;
}

.focus-coord-line {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  color: #64748b;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}

.focus-cite {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 6px;
  border-top: 1px dashed #e2e8f0;
}

.cite-doc {
  font-size: 11.5px;
  color: #475569;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.jump-btn {
  flex-shrink: 0;
  padding: 3px 8px;
  font-size: 11.5px;
  font-weight: 600;
  color: #2563eb;
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  border-radius: 6px;
}

.jump-btn:hover {
  background: #dbeafe;
}

/* Playback Timeline Bar */
.playback-bar {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 9px 12px;
  background: #f8fafc;
  border-top: 1px solid #e2e8f0;
}

.pb-controls {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.pb-btn {
  height: 26px;
  padding: 0 10px;
  border-radius: 7px;
  font-size: 11.5px;
  font-weight: 600;
  background: #ffffff;
  border: 1px solid #cbd5e1;
  color: #334155;
}

.pb-btn.primary {
  background: #2563eb;
  border-color: #2563eb;
  color: #ffffff;
}

.pb-btn:hover:not(.primary) {
  border-color: #2563eb;
  color: #1d4ed8;
}

.pb-track {
  display: flex;
  align-items: center;
  gap: 6px;
  overflow-x: auto;
  padding-bottom: 2px;
}

.pb-node {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px 4px 6px;
  border-radius: 999px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  flex-shrink: 0;
  transition: all 0.15s;
}

.pb-node.visited {
  border-color: #93c5fd;
  background: #eff6ff;
}

.pb-node.active {
  border-color: #2563eb;
  background: #dbeafe;
  box-shadow: 0 2px 8px rgba(37, 99, 235, 0.22);
}

.pb-dot {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  color: #ffffff;
  font-size: 10.5px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.pb-lbl {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  line-height: 1.15;
}

.pb-lbl em {
  font-style: normal;
  font-size: 10px;
  color: #64748b;
}

.pb-lbl strong {
  font-size: 11.5px;
  color: #0f172a;
}

/* Routes Strip */
.routes-strip {
  padding: 9px 12px;
  background: #ffffff;
  border-top: 1px solid #e2e8f0;
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.routes-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
  color: #1e293b;
}

.routes-tip {
  font-size: 11px;
  color: #64748b;
}

.routes-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
  gap: 7px;
  max-height: 160px;
  overflow-y: auto;
}

.route-card {
  text-align: left;
  padding: 7px 9px;
  border-radius: 8px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  display: flex;
  flex-direction: column;
  gap: 3px;
  transition: all 0.14s;
}

.route-card:hover,
.route-card.active {
  background: #eff6ff;
  border-color: #2563eb;
}

.rc-top {
  display: flex;
  align-items: center;
  gap: 5px;
  flex-wrap: wrap;
}

.rc-order {
  font-size: 10.5px;
  font-weight: 700;
  color: #2563eb;
  background: #dbeafe;
  padding: 1px 5px;
  border-radius: 4px;
}

.rc-path {
  font-size: 12px;
  font-weight: 600;
  color: #0f172a;
}

.rc-time {
  margin-left: auto;
  font-size: 10.5px;
  color: #92400e;
  background: #fef3c7;
  padding: 1px 5px;
  border-radius: 4px;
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
  font-weight: 500;
}

.rc-work {
  color: #64748b;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 190px;
}

.geo-summary {
  padding: 8px 12px;
  font-size: 12.5px;
  line-height: 1.55;
  color: #334155;
  background: #f8fafc;
  border-top: 1px solid #e2e8f0;
}

.geo-places-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 8px 12px 10px;
  background: #ffffff;
  border-top: 1px solid #f1f5f9;
}

.place-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 9px 3px 5px;
  border-radius: 999px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  font-size: 12px;
  color: #334155;
  transition: all 0.14s;
}

.place-chip:hover,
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

.chip-yr {
  font-size: 10.5px;
  color: #92400e;
  font-weight: 600;
}

.chip-fig {
  font-size: 10.5px;
  color: #64748b;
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

@media (max-width: 680px) {
  .geo-canvas-wrap {
    height: 310px;
  }
  .geo-card.tall .geo-canvas-wrap {
    height: 370px;
  }
  .map-legend-chip {
    display: none;
  }
  .geo-focus-card {
    right: 8px;
    left: 8px;
    width: auto;
    bottom: 8px;
  }
}
</style>
