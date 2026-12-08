import L from 'leaflet'
import { wgs84ToGcj02 } from '@/utils/geoTransform'

export type BasemapKind = 'amap_vec' | 'amap_sat' | 'osm'

export const BASEMAP_OPTIONS: Array<{ key: BasemapKind; label: string }> = [
  { key: 'amap_vec', label: '高德地图' },
  { key: 'amap_sat', label: '高德卫星' },
  { key: 'osm', label: '国际底图' },
]

export function projectToBasemap(lat: number, lng: number, basemap: BasemapKind): [number, number] {
  if (basemap === 'osm') return [lat, lng]
  return wgs84ToGcj02(lat, lng)
}

export function buildBasemapLayers(
  kind: BasemapKind,
  onTileError?: () => void
): L.Layer[] {
  const attachGuards = (layer: L.TileLayer) => {
    layer.on('tileloadstart', (ev: any) => {
      if (ev?.tile) {
        ev.tile.referrerPolicy = 'no-referrer'
      }
    })
    if (onTileError) {
      layer.on('tileerror', onTileError)
    }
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
