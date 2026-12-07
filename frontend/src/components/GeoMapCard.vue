<template>
  <div class="geo-card" :class="{ fullscreen: isFullscreen, tall: tall }">
    <div class="geo-head">
      <div class="geo-title-wrap">
        <span class="geo-badge">真实地理定位</span>
        <strong class="geo-title">{{ mapData.title || '文献地名交互地图' }}</strong>
        <span class="geo-counts">
          {{ mapData.points.length }} 处坐标
          <template v-if="mapData.routes?.length"> · {{ mapData.routes.length }} 条关联路径</template>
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

        <button type="button" class="geo-btn" title="适应全部坐标" @click="fitAllBounds">总览</button>
        <button type="button" class="geo-btn" @click="toggleFullscreen">
          {{ isFullscreen ? '还原' : '全屏' }}
        </button>
      </div>
    </div>

    <div class="geo-canvas-wrap">
      <div ref="mapElRef" class="geo-leaflet" />

      <div v-if="tileWarning" class="tile-warn-pill">
        {{ tileWarning }}
      </div>

      <div v-if="selectedPoint" class="geo-focus-card">
        <div class="focus-top">
          <div class="focus-name-row">
            <span class="focus-num">{{ selectedIndex + 1 }}</span>
            <strong class="focus-name">{{ selectedPoint.name }}</strong>
            <span v-if="selectedPoint.modern_name && selectedPoint.modern_name !== selectedPoint.name" class="focus-modern">
              → {{ selectedPoint.modern_name }}
            </span>
          </div>
          <button type="button" class="focus-close" title="关闭详情" @click="selectedId = ''">✕</button>
        </div>

        <div class="focus-meta">
          <span class="src-pill" :class="sourceClass(selectedPoint.source)">{{ selectedPoint.source || '权威地理库' }}</span>
          <span v-if="selectedPoint.category" class="cat-pill">{{ selectedPoint.category }}</span>
          <span class="coord-txt">{{ formatLatLng(selectedPoint.lat, selectedPoint.lng) }}</span>
        </div>

        <p v-if="selectedPoint.context" class="focus-ctx">{{ selectedPoint.context }}</p>

        <div v-if="selectedPoint.document_id" class="focus-cite">
          <span class="cite-doc" :title="selectedPoint.filename">
            《{{ selectedPoint.filename }}》 第 {{ selectedPoint.page_number || 1 }} 页
          </span>
          <button
            type="button"
            class="jump-btn"
            @click="emitJump(selectedPoint)"
          >
            定位原文 ↗
          </button>
        </div>
      </div>
    </div>

    <div v-if="mapData.summary" class="geo-summary">
      {{ mapData.summary }}
    </div>

    <div class="geo-places-bar">
      <button
        v-for="(pt, idx) in mapData.points"
        :key="pt.id"
        type="button"
        class="place-chip"
        :class="{ active: selectedId === pt.id }"
        @click="focusPoint(pt)"
      >
        <span class="chip-idx">{{ idx + 1 }}</span>
        <span class="chip-name">{{ pt.name }}</span>
        <span v-if="pt.page_number" class="chip-pg">p.{{ pt.page_number }}</span>
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import type { GeoMapData, GeoMapPoint } from '@/types/ocr'
import { formatLatLng, wgs84ToGcj02 } from '@/utils/geoTransform'

type BasemapKind = 'amap_vec' | 'amap_sat' | 'osm'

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
const tileWarning = ref('')

let mapInstance: L.Map | null = null
let tileLayers: L.Layer[] = []
let overlayGroup: L.LayerGroup | null = null
let markersById = new Map<string, L.Marker>()
let resizeObs: ResizeObserver | null = null
let tileErrCount = 0

const selectedIndex = computed(() => props.mapData.points.findIndex((p) => p.id === selectedId.value))
const selectedPoint = computed(() =>
  selectedIndex.value >= 0 ? props.mapData.points[selectedIndex.value] : null
)

function displayLatLng(pt: GeoMapPoint): [number, number] {
  if (basemap.value === 'osm') {
    return [pt.lat, pt.lng]
  }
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

function buildTileLayers(kind: BasemapKind): L.Layer[] {
  const onErr = () => {
    tileErrCount += 1
    if (tileErrCount >= 6 && kind !== 'osm') {
      tileWarning.value = '高德底图加载受限，已切换国际标准底图'
      setBasemap('osm')
    } else if (tileErrCount >= 8) {
      tileWarning.value = '当前网络底图瓦片加载缓慢，坐标点位与文献定位仍可用'
    }
  }

  if (kind === 'amap_vec') {
    const vec = L.tileLayer(
      'https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}',
      {
        subdomains: ['1', '2', '3', '4'],
        maxZoom: 18,
        minZoom: 2,
        attribution: '高德地图',
      }
    )
    vec.on('tileerror', onErr)
    return [vec]
  }

  if (kind === 'amap_sat') {
    const sat = L.tileLayer(
      'https://webst0{s}.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}',
      {
        subdomains: ['1', '2', '3', '4'],
        maxZoom: 18,
        minZoom: 2,
        attribution: '高德卫星',
      }
    )
    const road = L.tileLayer(
      'https://webst0{s}.is.autonavi.com/appmaptile?style=8&x={x}&y={y}&z={z}',
      {
        subdomains: ['1', '2', '3', '4'],
        maxZoom: 18,
        minZoom: 2,
        opacity: 0.9,
      }
    )
    sat.on('tileerror', onErr)
    return [sat, road]
  }

  const osm = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    subdomains: ['a', 'b', 'c'],
    maxZoom: 18,
    minZoom: 2,
    attribution: '© OpenStreetMap',
  })
  osm.on('tileerror', onErr)
  return [osm]
}

function applyTiles() {
  if (!mapInstance) return
  for (const ly of tileLayers) {
    mapInstance.removeLayer(ly)
  }
  tileErrCount = 0
  tileLayers = buildTileLayers(basemap.value)
  for (const ly of tileLayers) {
    ly.addTo(mapInstance)
  }
}

function renderOverlays(shouldFit = true) {
  if (!mapInstance) return
  if (!overlayGroup) {
    overlayGroup = L.layerGroup().addTo(mapInstance)
  }
  overlayGroup.clearLayers()
  markersById.clear()

  const pts = props.mapData.points || []
  const posMap = new Map<string, [number, number]>()
  const latLngs: L.LatLngExpression[] = []

  pts.forEach((pt, idx) => {
    const coords = displayLatLng(pt)
    posMap.set(pt.id, coords)
    latLngs.push(coords)

    const isAct = selectedId.value === pt.id
    const icon = L.divIcon({
      className: 'geo-pin-wrapper',
      html: `<div class="geo-pin${isAct ? ' is-active' : ''}">
        <span class="geo-pin-dot"><span class="geo-pin-num">${idx + 1}</span></span>
        <span class="geo-pin-lbl">${escHtml(pt.name)}</span>
      </div>`,
      iconSize: [0, 0],
      iconAnchor: [12, 12],
    })

    const marker = L.marker(coords, { icon, title: `${pt.name} (${pt.modern_name})` })
    marker.on('click', () => {
      selectedId.value = pt.id
      renderOverlays(false)
    })
    marker.addTo(overlayGroup!)
    markersById.set(pt.id, marker)
  })

  for (const rt of props.mapData.routes || []) {
    const a = posMap.get(rt.from_id)
    const b = posMap.get(rt.to_id)
    if (!a || !b) continue
    const line = L.polyline([a, b], {
      color: '#2563eb',
      weight: 2.5,
      opacity: 0.78,
      dashArray: '6 5',
    })
    if (rt.label) {
      line.bindTooltip(escHtml(rt.label), { sticky: true, direction: 'center' })
    }
    line.addTo(overlayGroup!)
  }

  if (shouldFit && latLngs.length) {
    if (latLngs.length === 1) {
      mapInstance.setView(latLngs[0], 9, { animate: false })
    } else {
      const bounds = L.latLngBounds(latLngs)
      mapInstance.fitBounds(bounds, { padding: [42, 42], maxZoom: 11, animate: false })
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

function fitAllBounds() {
  if (!mapInstance) return
  const pts = props.mapData.points || []
  if (!pts.length) return
  const coords = pts.map((p) => displayLatLng(p))
  if (coords.length === 1) {
    mapInstance.flyTo(coords[0], 9, { duration: 0.5 })
  } else {
    mapInstance.flyToBounds(L.latLngBounds(coords), { padding: [42, 42], maxZoom: 11, duration: 0.5 })
  }
}

function focusPoint(pt: GeoMapPoint) {
  selectedId.value = pt.id
  renderOverlays(false)
  if (mapInstance) {
    const coords = displayLatLng(pt)
    const targetZoom = Math.max(mapInstance.getZoom(), 8)
    mapInstance.flyTo(coords, targetZoom, { duration: 0.45 })
  }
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
    fitAllBounds()
  }, 60)
}

function initMap() {
  if (!mapElRef.value || mapInstance) return
  mapInstance = L.map(mapElRef.value, {
    center: [35.0, 105.0],
    zoom: 4,
    zoomControl: true,
    attributionControl: true,
  })
  applyTiles()
  renderOverlays(true)

  if (typeof ResizeObserver !== 'undefined') {
    resizeObs = new ResizeObserver(() => {
      mapInstance?.invalidateSize()
    })
    resizeObs.observe(mapElRef.value)
  }
}

watch(
  () => props.mapData,
  async () => {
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

.geo-canvas-wrap {
  position: relative;
  width: 100%;
  height: 360px;
  background: #e2e8f0;
}

.geo-card.tall .geo-canvas-wrap {
  height: 440px;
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
  background: rgba(15, 23, 42, 0.8);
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
  width: min(320px, calc(100% - 24px));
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
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: #dc2626;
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
  gap: 6px;
  font-size: 11px;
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

.cat-pill {
  background: #f1f5f9;
  color: #475569;
  padding: 1px 6px;
  border-radius: 4px;
}

.coord-txt {
  color: #64748b;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}

.focus-ctx {
  margin: 0;
  font-size: 12px;
  line-height: 1.5;
  color: #334155;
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
  background: #dc2626;
  color: #ffffff;
}

.chip-pg {
  font-size: 10.5px;
  color: #94a3b8;
}

/* Global un-scoped styles for Leaflet custom divIcon pins */
:deep(.geo-pin-wrapper) {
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
}

:deep(.geo-pin-dot) {
  width: 22px;
  height: 22px;
  border-radius: 50% 50% 50% 0;
  transform: rotate(-45deg);
  background: #dc2626;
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
  background: #2563eb;
  transform: rotate(-45deg) scale(1.16);
}

:deep(.geo-pin-lbl) {
  background: rgba(255, 255, 255, 0.94);
  color: #0f172a;
  border: 1px solid #cbd5e1;
  border-radius: 5px;
  padding: 1px 6px;
  font-size: 11.5px;
  font-weight: 600;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.14);
}

:deep(.geo-pin.is-active .geo-pin-lbl) {
  background: #1d4ed8;
  color: #ffffff;
  border-color: #1e40af;
}

@media (max-width: 680px) {
  .geo-canvas-wrap {
    height: 300px;
  }
  .geo-card.tall .geo-canvas-wrap {
    height: 350px;
  }
  .geo-focus-card {
    right: 8px;
    left: 8px;
    width: auto;
    bottom: 8px;
  }
}
</style>
