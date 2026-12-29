<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElSelectV2 } from 'element-plus'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import land from '@/assets/east-asia-land.json'
import { clock } from '@/format'

const props = defineProps({
  network: { type: Object, default: null },
  journey: { type: Object, default: null },
  activeStop: { type: Number, default: null },
})
const emit = defineEmits(['select-stop'])
const surface = ref()
const viewport = ref()
const markerSearch = ref('')
const selectedStation = ref(null)
const onlineMap = ref(true)
const tracks = ref(false)
const onlineUnavailable = ref(false)
const overview = [[16, 73], [54, 136]]
const preferReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
const located = computed(() => (props.journey?.stops || []).filter((stop) => stop.coordinates))
const stationOptions = computed(() => (props.network?.stations || []).filter((station) => {
  const query = markerSearch.value.trim().toLowerCase()
  return !query || station.name.includes(query) || station.city?.includes(query)
    || station.code?.toLowerCase().startsWith(query) || station.pinyin?.startsWith(query) || station.initials?.startsWith(query)
}).map((station) => ({ label: station.name, value: station.id, code: station.code })))
const stationLookup = computed(() => new Map(props.network?.stations.map((station) => [station.id, station])))
const stations = new Map()
const orderStops = new Map()
let observer, map, routeLayer, stationLayer, networkLine, streetLayer, tracksLayer
let searchMarker = null

const latLng = ([lon, lat]) => [lat, lon]

function popup(title, detail) {
  const content = document.createElement('div')
  const heading = document.createElement('strong')
  heading.textContent = title
  content.append(heading)
  if (detail) {
    const line = document.createElement('div')
    line.textContent = detail
    content.append(line)
  }
  return content
}

function setupTiles() {
  streetLayer = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19, maxNativeZoom: 19, pane: 'streets',
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  })
  streetLayer.on('tileerror', () => { onlineUnavailable.value = true })
  streetLayer.on('tileload', () => { onlineUnavailable.value = false })
  tracksLayer = L.tileLayer('https://{s}.tiles.openrailwaymap.org/standard/{z}/{x}/{y}.png', {
    minZoom: 6, maxNativeZoom: 19, maxZoom: 19, pane: 'tracks', opacity: .85,
    attribution: '<a href="https://www.openrailwaymap.org/">OpenRailwayMap</a> · © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  })
  syncTiles()
}

function syncTiles() {
  if (!map || !streetLayer) return
  for (const [enabled, layer] of [[onlineMap.value, streetLayer], [tracks.value, tracksLayer]]) {
    if (enabled && !map.hasLayer(layer)) layer.addTo(map)
    if (!enabled && map.hasLayer(layer)) layer.remove()
  }
}

function paintNetwork() {
  if (!map) return
  stationLayer.clearLayers()
  stations.clear()
  for (const station of props.network?.stations || []) {
    const point = L.circleMarker(latLng(station.coordinates), {
      pane: 'rail-stations', radius: 3.5, color: '#f1faf5', weight: 1.25,
      fillColor: '#166353', fillOpacity: .95, bubblingMouseEvents: false,
    }).bindPopup(popup(station.name, [station.city !== station.name ? station.city : null, station.code].filter(Boolean).join(' · ')))
    stations.set(station.id, point)
    stationLayer.addLayer(point)
  }
  const lines = (props.network?.links || []).flatMap(([start, end]) => (
    stations.has(start) && stations.has(end) ? [[stations.get(start).getLatLng(), stations.get(end).getLatLng()]] : []
  ))
  networkLine.setLatLngs(lines)
  paintNetworkVisibility()
}

function paintNetworkVisibility() {
  if (!map) return
  const show = map.getZoom() >= 8
  if (show && !map.hasLayer(stationLayer)) stationLayer.addTo(map)
  if (!show && map.hasLayer(stationLayer)) stationLayer.remove()
  networkLine.setStyle({ opacity: props.journey ? .28 : .68, weight: map.getZoom() >= 9 ? 1.6 : 1.15 })
}

function resetOverview() {
  map?.fitBounds(overview, { padding: [16, 25], animate: false })
}

function fitJourney() {
  if (!map || !located.value.length) return
  map.fitBounds(located.value.map((stop) => latLng(stop.coordinates)), {
    paddingTopLeft: [46, 70], paddingBottomRight: [46, 42], maxZoom: 12,
    animate: !preferReducedMotion.matches,
  })
}

function paintJourney() {
  if (!map) return
  routeLayer.clearLayers()
  orderStops.clear()
  paintNetworkVisibility()
  if (!props.journey) return
  const segments = [[]]
  for (const stop of props.journey.stops) {
    if (stop.coordinates) segments.at(-1).push(latLng(stop.coordinates))
    else segments.push([])
  }
  const drawable = segments.filter((segment) => segment.length > 1)
  L.polyline(drawable, { pane: 'order-line', color: '#fff', opacity: .96, weight: 9, interactive: false }).addTo(routeLayer)
  L.polyline(drawable, { pane: 'order-line', color: '#007854', weight: 5, interactive: false }).addTo(routeLayer)
  props.journey.stops.forEach((stop, index, all) => {
    if (!stop.coordinates) return
    const marker = L.circleMarker(latLng(stop.coordinates), {
      pane: 'order-stops', radius: index === 0 || index === all.length - 1 ? 7 : 5.5,
      color: '#007854', fillColor: '#f6fff5', weight: 2.5, fillOpacity: 1, bubblingMouseEvents: false,
    })
    const time = index === 0 ? `计划出发 ${clock(stop.departure_at)}` : `计划到达 ${clock(stop.arrival_at)}`
    marker.bindPopup(popup(stop.name, time), { autoPan: false })
    marker.on('click', () => emit('select-stop', stop.seq))
    marker.addTo(routeLayer)
    orderStops.set(stop.seq, marker)
  })
  fitJourney()
}

function findStation(id) {
  selectedStation.value = id
  if (!map) return
  searchMarker?.remove()
  const station = stationLookup.value.get(id)
  if (!station) return
  const point = latLng(station.coordinates)
  map.setView(point, Math.max(10, map.getZoom()), { animate: !preferReducedMotion.matches })
  searchMarker = L.circleMarker(point, {
    pane: 'order-stops', radius: 6, fillColor: '#f9d76c', color: '#263c33', weight: 2, fillOpacity: 1,
  }).bindPopup(popup(station.name, [station.city, station.code].filter(Boolean).join(' · ')), { autoPan: false }).addTo(map)
  searchMarker.openPopup()
}

function toggleFullscreen() {
  if (document.fullscreenElement === surface.value) document.exitFullscreen?.()
  else surface.value?.requestFullscreen?.().catch(() => {})
}

watch([onlineMap, tracks], syncTiles)
watch(() => props.network, paintNetwork)
watch(() => props.journey, paintJourney)
watch(() => props.activeStop, (seq, oldSeq) => {
  orderStops.get(oldSeq)?.setStyle({ fillColor: '#f6fff5' })
  const marker = orderStops.get(seq)
  if (marker && map) {
    marker.setStyle({ fillColor: '#f9d76c' })
    map.panTo(marker.getLatLng(), { animate: !preferReducedMotion.matches })
    marker.openPopup()
  }
})

onMounted(() => {
  map = L.map(viewport.value, { preferCanvas: true, scrollWheelZoom: true, zoomControl: false, zoomSnap: .25, maxZoom: 19 })
  map.setMaxBounds([[3, 43], [65, 159]])
  for (const [name, z] of [['streets', 215], ['tracks', 260], ['rail-lines', 410], ['rail-stations', 420], ['order-line', 430], ['order-stops', 440]]) {
    map.createPane(name).style.zIndex = z
  }
  map.attributionControl.setPrefix('<a href="https://leafletjs.com/">Leaflet</a>')
  map.attributionControl.addAttribution('<a href="https://www.naturalearthdata.com/">Natural Earth</a>')
  L.geoJSON({ type: 'MultiPolygon', coordinates: land }, {
    interactive: false, style: { fillColor: '#dce8df', fillOpacity: 1, color: '#a8bfb2', weight: 1 },
  }).addTo(map)
  // 离线陆地层放在线瓦片之后，铁路数据始终画在两者上方。
  const basemapPane = map.getPane('overlayPane')
  basemapPane.style.zIndex = 205
  networkLine = L.polyline([], { pane: 'rail-lines', interactive: false, color: '#4b806e' }).addTo(map)
  stationLayer = L.layerGroup()
  routeLayer = L.layerGroup().addTo(map)
  setupTiles()
  resetOverview()
  paintNetwork()
  paintJourney()
  map.on('zoomend', paintNetworkVisibility)
  observer = new ResizeObserver(() => map?.invalidateSize({ pan: false }))
  observer.observe(viewport.value)
})

onBeforeUnmount(() => {
  observer?.disconnect()
  map?.remove()
  map = undefined
})
</script>

<template>
  <div ref="surface" class="rail-map-surface">
    <div ref="viewport" class="rail-map-viewport" role="region" aria-label="可交互铁路地图，可用方向键平移"></div>
    <div class="rail-map-search">
      <ElSelectV2 :model-value="selectedStation" :options="stationOptions" :append-to="surface" aria-label="地图车站搜索"
                  placeholder="搜索车站并定位" filterable clearable default-first-option
                  :filter-method="(value) => markerSearch = value"
                  @visible-change="(open) => { if (!open) markerSearch = '' }" @update:model-value="findStation">
        <template #default="{ item }"><span>{{ item.label }}</span><span class="station-code">{{ item.code }}</span></template>
      </ElSelectV2>
    </div>
    <div class="rail-map-tools" aria-label="地图控制">
      <button type="button" aria-label="放大地图" title="放大地图" @click="map?.zoomIn()">+</button>
      <button type="button" aria-label="缩小地图" title="缩小地图" @click="map?.zoomOut()">−</button>
      <button type="button" aria-label="铁路网络总览" title="铁路网络总览" @click="resetOverview">⌂</button>
      <button v-if="located.length" type="button" aria-label="定位订单路线" title="定位订单路线" @click="fitJourney">◎</button>
      <button type="button" aria-label="切换全屏" title="切换全屏" @click="toggleFullscreen">⛶</button>
    </div>
    <div class="rail-map-legend">
      <label><input v-model="onlineMap" type="checkbox"> 在线底图</label>
      <label><input v-model="tracks" type="checkbox"> 铁路实线 <small>放大可见</small></label>
      <span><i></i>时刻表站点连线</span>
      <span v-if="journey"><i class="legend-route"></i>{{ journey.trip.code }} 订单区间</span>
      <span v-if="onlineMap && onlineUnavailable">在线底图暂不可用</span>
    </div>
  </div>
</template>
