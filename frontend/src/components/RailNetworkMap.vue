<script setup>
import { computed, inject, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { LngLatBounds, Map as LibreMap, Popup, ScaleControl } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { atlasLayers, atlasStyle, feature, featureCollection, stationDotIds, stationLayerIds } from './rail-atlas-style'
import { clock } from '@/format'

const props = defineProps({
  atlas: { type: Object, required: true },
  journey: { type: Object, default: null },
  activeStop: { type: Number, default: null },
  selected: { type: Object, default: null },
  filters: { type: Object, required: true },
  layout: { type: Object, required: true },
})
const emit = defineEmits(['inspect', 'select-stop', 'about', 'ready', 'clear'])
const root = ref()
const viewport = ref()
const inset = ref()
const failure = ref('')
const darkAppearance = inject('darkAppearance')
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
const located = computed(() => props.journey?.stops.filter((stop) => stop.coordinates) || [])
const railById = new Map(props.atlas.layers.rail.features.map((item) => [item.properties.k, item]))
let map, miniMap, popup, observer, ready, miniReady, moveTimer, isNarrow
let cameraTarget = 'overview'
const overview = [[73.4, 18], [135.1, 53.5]]
const labelLayers = {
  province: ['atlas-province-name'], city: ['atlas-city-name', 'atlas-capital-name'],
  county: ['atlas-county-name'], borders: ['atlas-province-border'], junctions: ['atlas-junctions'],
  stations: stationLayerIds, labels: ['atlas-line-names'],
}

function duration(milliseconds) {
  return reducedMotion.matches ? 0 : milliseconds
}

function cameraPadding() {
  if (root.value.clientWidth <= 820) return { left: 30, right: 30, top: 49, bottom: 42 }
  return { left: props.layout.left ? 406 : 40, right: props.layout.right ? 349 : 52, top: 68, bottom: 52 }
}

function mapBounds(bounds, animate = true, maxZoom = 10) {
  if (map && !bounds.isEmpty()) map.fitBounds(bounds, { padding: cameraPadding(), duration: animate ? duration(650) : 0, maxZoom })
}

function fitOverview(animate = true) {
  if (!ready) return
  cameraTarget = 'overview'
  popup?.remove()
  mapBounds(new LngLatBounds(overview), animate, 5)
}

function fitJourney(animate = true) {
  if (!ready || !located.value.length) return
  cameraTarget = 'order'
  popup?.remove()
  const bounds = new LngLatBounds()
  located.value.forEach((stop) => bounds.extend(stop.coordinates))
  mapBounds(bounds, animate, 11)
}

function focusPoint(coordinates, zoom, animate) {
  const padding = cameraPadding()
  const offset = [(padding.left - padding.right) / 2, (padding.top - padding.bottom) / 2]
  map.easeTo({ center: coordinates, zoom, offset, duration: animate ? duration(550) : 0 })
}

function drawSelection(animate = true) {
  if (!ready) return
  const selected = props.selected
  const isLine = selected?.kind === 'line'
  const line = isLine ? railById.get(selected.item.id) : null
  const station = selected?.kind === 'station' ? selected.item : null
  map.getSource('selected').setData(featureCollection(line ? [line] : []))
  map.getSource('stop').setData(featureCollection(station ? [feature('Point', station.coordinates)] : []))
  if (cameraTarget !== 'stop' || selected) popup?.remove()
  if (line) {
    cameraTarget = 'selection'
    const bounds = new LngLatBounds()
    for (const points of line.geometry.coordinates) for (const point of points) bounds.extend(point)
    mapBounds(bounds, animate)
  } else if (station) {
    cameraTarget = 'selection'
    focusPoint(station.coordinates, Math.max(7.4, map.getZoom()), animate)
  } else if (cameraTarget === 'selection') {
    if (located.value.length) fitJourney(animate)
    else fitOverview(animate)
  }
}

function drawJourney() {
  if (!ready) return
  const stops = props.journey?.stops || []
  const sections = [[]]
  stops.forEach((stop) => {
    if (stop.coordinates) sections.at(-1).push(stop.coordinates)
    else sections.push([])
  })
  const lines = sections.filter((part) => part.length > 1).map((part) => feature('LineString', part))
  const points = stops.flatMap((stop, index) => stop.coordinates ? [feature('Point', stop.coordinates,
    { n: stop.name, seq: stop.seq, terminal: index === 0 || index === stops.length - 1 })] : [])
  map.getSource('order').setData(featureCollection([...lines, ...points]))
  if (located.value.length) fitJourney()
  else if (cameraTarget === 'order') fitOverview()
}

function showStop(sequence) {
  if (!ready) return
  const stop = props.journey?.stops.find((item) => item.seq === sequence)
  if (!stop?.coordinates) return
  if (props.selected) emit('clear')
  cameraTarget = 'stop'
  const text = document.createElement('div')
  const title = document.createElement('strong')
  title.textContent = stop.name
  const time = document.createElement('div')
  time.textContent = stop === props.journey.stops[0] ? `计划出发 ${clock(stop.departure_at)}` : `计划到达 ${clock(stop.arrival_at)}`
  text.append(title, time)
  popup.setLngLat(stop.coordinates).setDOMContent(text).addTo(map)
  focusPoint(stop.coordinates, Math.max(5, map.getZoom()), true)
}

function syncFilters() {
  if (!ready) return
  const speed = ['in', ['get', 's'], ['literal', props.filters.speeds]]
  for (const id of ['atlas-rail', 'atlas-rail-hit', 'atlas-rail-casing']) map.setFilter(id, speed)
  map.setFilter('atlas-line-names', ['all', speed, ['<=', ['get', 'z'], ['step', ['zoom'], 1, 4.65, 2, 6.7, 3, 8.25, 4]]])
  for (const [key, layerIds] of Object.entries(labelLayers)) {
    for (const id of layerIds) map.setLayoutProperty(id, 'visibility', props.filters[key] ? 'visible' : 'none')
  }
}

function pick(event) {
  const box = [[event.point.x - 5, event.point.y - 5], [event.point.x + 5, event.point.y + 5]]
  const features = map.queryRenderedFeatures(box, { layers: ['atlas-order-points', ...stationDotIds, 'atlas-rail-hit'] })
  const stop = features.find((point) => point.layer.id === 'atlas-order-points')
  if (stop) {
    emit('select-stop', stop.properties.seq)
    if (props.activeStop === stop.properties.seq) showStop(stop.properties.seq)
    return
  }
  const station = features.find((item) => stationDotIds.includes(item.layer.id))
  if (station) emit('inspect', 'station', station.properties.id)
  else if (features.length) emit('inspect', 'line', features[0].properties.k)
}

function toggleFullscreen() {
  const container = root.value?.parentElement
  if (document.fullscreenElement) document.exitFullscreen?.().catch(() => {})
  else container?.requestFullscreen?.().catch(() => {})
}

function insetLayers(dark) {
  return [
    { id: 'sea', type: 'background', paint: { 'background-color': dark ? '#12282f' : '#c6dada' } },
    { id: 'land', type: 'fill', source: 'land', paint: { 'fill-color': dark ? '#273631' : '#f0e7d5' } },
  ]
}

function applyLayerPaint(target, layers) {
  for (const { id, paint } of layers) {
    for (const [property, value] of Object.entries(paint)) target.setPaintProperty(id, property, value)
  }
}

function setupInset() {
  if (!inset.value || root.value.clientWidth <= 1100) return
  try {
    miniMap = new LibreMap({
      container: inset.value, interactive: false, attributionControl: false, renderWorldCopies: false,
      center: [115, 12.5], zoom: 2.55,
      style: { version: 8, sources: {
        land: { type: 'geojson', data: props.atlas.layers.land },
      }, layers: insetLayers(darkAppearance.value) },
    })
    miniMap.on('load', () => {
      miniReady = true
      applyLayerPaint(miniMap, insetLayers(darkAppearance.value))
      miniMap.fitBounds([[105, 3.7], [124, 24.4]], { padding: 5, duration: 0 })
    })
  } catch { /* The inset is supplementary. */ }
}

onMounted(() => {
  const glyphs = new URL(`${import.meta.env.BASE_URL}rail-atlas/fonts/`, window.location.origin).href + '{fontstack}/{range}.pbf'
  const initialAppearance = darkAppearance.value
  try {
    map = new LibreMap({
      container: viewport.value, style: atlasStyle(props.atlas.layers, props.atlas.index.stations, glyphs, initialAppearance),
      center: [104.3, 35.2], zoom: 3, minZoom: 2, maxZoom: 15, maxPitch: 0,
      renderWorldCopies: false, dragRotate: false, touchPitch: false,
      localIdeographFontFamily: 'Microsoft YaHei, PingFang SC, Noto Sans CJK SC, sans-serif',
      attributionControl: false,
    })
  } catch {
    failure.value = '此浏览器无法启动地图绘制。仍可使用线路、车站和订单档案。'
    return
  }
  map.getCanvas().setAttribute('aria-label', '中国客运铁路交互地图')
  map.touchZoomRotate.disableRotation()
  map.keyboard.disableRotation()
  map.addControl(new ScaleControl({ maxWidth: 105, unit: 'metric' }), 'bottom-right')
  popup = new Popup({ closeButton: true, offset: 9 })
  isNarrow = root.value.clientWidth <= 820
  map.once('load', () => {
    ready = true
    if (initialAppearance !== darkAppearance.value) applyLayerPaint(map, atlasLayers(darkAppearance.value))
    syncFilters()
    fitOverview(false)
    drawJourney()
    drawSelection(false)
    setupInset()
    emit('ready')
  })
  map.on('click', pick)
  for (const id of [...stationDotIds, 'atlas-rail-hit', 'atlas-order-points']) {
    map.on('mouseenter', id, () => { map.getCanvas().style.cursor = 'pointer' })
    map.on('mouseleave', id, () => { map.getCanvas().style.cursor = '' })
  }
  observer = new ResizeObserver(() => {
    map?.resize()
    miniMap?.resize()
    const narrow = root.value.clientWidth <= 820
    if (!ready || narrow === isNarrow) return
    isNarrow = narrow
    if (cameraTarget === 'selection') drawSelection(false)
    else if (located.value.length) fitJourney(false)
    else fitOverview(false)
  })
  observer.observe(viewport.value)
})

watch(darkAppearance, (dark) => {
  if (ready) applyLayerPaint(map, atlasLayers(dark))
  if (miniReady) applyLayerPaint(miniMap, insetLayers(dark))
})
watch(() => props.filters, syncFilters, { deep: true })
watch(() => props.journey, drawJourney)
watch(() => props.selected, () => drawSelection())
watch(() => props.activeStop, showStop)
watch(() => props.layout, () => {
  clearTimeout(moveTimer)
  moveTimer = setTimeout(() => {
    if (cameraTarget === 'overview') fitOverview(false)
    else if (cameraTarget === 'selection') drawSelection(false)
    else if (cameraTarget === 'order') fitJourney(false)
  }, 50)
}, { deep: true })

onBeforeUnmount(() => {
  clearTimeout(moveTimer)
  observer?.disconnect()
  miniMap?.remove()
  map?.remove()
  map = miniMap = null
})
</script>

<template>
  <div ref="root" class="atlas-map">
    <div ref="viewport" class="atlas-viewport" aria-label="中国铁路地图"></div>
    <div v-if="failure" class="atlas-map-error" role="alert">{{ failure }}</div>
    <div class="atlas-tools" :class="{ 'atlas-tools-detail': layout.right }" aria-label="地图控制">
      <button type="button" title="放大" aria-label="放大地图" :disabled="!!failure" @click="map?.zoomIn({ duration: duration(220) })">＋</button>
      <button type="button" title="缩小" aria-label="缩小地图" :disabled="!!failure" @click="map?.zoomOut({ duration: duration(220) })">−</button>
      <button type="button" title="全国总览" aria-label="铁路网络总览" :disabled="!!failure" @click="fitOverview()">⌖</button>
      <button v-if="located.length" type="button" title="定位订单区间" aria-label="定位订单区间" :disabled="!!failure" @click="fitJourney()">◎</button>
      <button type="button" title="切换全屏" aria-label="切换全屏" @click="toggleFullscreen">⛶</button>
      <button type="button" title="数据与方法" aria-label="数据与方法" @click="emit('about')">ⓘ</button>
    </div>
    <div class="atlas-north" aria-hidden="true"><i></i>N</div>
    <aside v-if="!failure" v-show="!layout.right" class="atlas-inset" aria-label="南海地理位置示意">
      <div ref="inset"></div><span>南海</span>
    </aside>
  </div>
</template>
