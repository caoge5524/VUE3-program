<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import land from '@/assets/east-asia-land.json'

const props = defineProps({
  network: { type: Object, default: null },
  journey: { type: Object, default: null },
  activeStop: { type: Number, default: null },
})
const canvas = ref()
const overview = [[74, 16], [137, 54]]
const cities = [
  ['乌鲁木齐', 87.62, 43.8], ['拉萨', 91.13, 29.65], ['兰州', 103.83, 36.06],
  ['昆明', 102.71, 25.05], ['成都', 104.07, 30.67], ['西安', 108.94, 34.34],
  ['广州', 113.26, 23.13], ['北京', 116.41, 39.90], ['武汉', 114.31, 30.59],
  ['上海', 121.47, 31.23], ['沈阳', 123.43, 41.81], ['哈尔滨', 126.64, 45.76],
]
const waterLabels = [['渤海', 119.4, 38.8], ['黄海', 123.1, 34.9], ['东海', 125, 27]]
const project = ([lon, lat]) => [lon, -180 / Math.PI * Math.asinh(Math.tan(lat * Math.PI / 180))]
const landShapes = land.map((polygon) => polygon.map((ring) => ring.map(project)))
const cityPoints = cities.map(([label, lon, lat]) => [label, project([lon, lat])])
const waterPoints = waterLabels.map(([label, lon, lat]) => [label, project([lon, lat])])
const points = computed(() => new Map(props.network?.stations.map((station) => [station.id, project(station.coordinates)])))
const routePoints = computed(() => (props.journey?.stops || []).map((stop) => ({
  ...stop, point: stop.coordinates ? project(stop.coordinates) : null,
})))
const mappedRoute = computed(() => routePoints.value.filter((stop) => stop.point))
const canFit = computed(() => mappedRoute.value.length > 0)
const zoomText = ref('')
let observer
let frame
let drag
let width = 0
let height = 0
let pixelRatio = 1
let center = [0, 0]
let scale = 1
let minimumScale = 1
let followView = true

function screen(point) {
  return [(point[0] - center[0]) * scale + width / 2, (point[1] - center[1]) * scale + height / 2]
}

function schedulePaint() {
  if (!frame) frame = requestAnimationFrame(paint)
}

function trace(ctx, coords, closed = false) {
  let continuation = false
  for (const point of coords) {
    if (!point) {
      continuation = false
      continue
    }
    if (continuation) ctx.lineTo(...screen(point))
    else ctx.moveTo(...screen(point))
    continuation = true
  }
  if (closed) ctx.closePath()
}

function dot(ctx, point, size, color) {
  ctx.beginPath()
  ctx.arc(...screen(point), size, 0, 2 * Math.PI)
  ctx.fillStyle = color
  ctx.fill()
}

function label(ctx, point, text, color, offset = 7, background = null) {
  const [x, y] = screen(point)
  if (x < 0 || x > width || y < 0 || y > height) return
  const textWidth = ctx.measureText(text).width
  const left = x + offset + textWidth + 10 > width ? Math.max(4, x - offset - textWidth) : x + offset
  if (background) {
    ctx.fillStyle = background
    ctx.beginPath()
    ctx.roundRect(left - 5, y - 23, textWidth + 10, 20, 5)
    ctx.fill()
  }
  ctx.fillStyle = color
  ctx.fillText(text, left, y - (background ? 9 : 5))
}

function paint() {
  frame = undefined
  if (!width || !height) return
  const ctx = canvas.value?.getContext('2d')
  if (!ctx) return
  ctx.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0)
  ctx.fillStyle = '#102d31'
  ctx.fillRect(0, 0, width, height)
  ctx.fillStyle = '#1c3e3c'
  ctx.strokeStyle = '#365a54'
  ctx.lineWidth = .75
  for (const polygon of landShapes) {
    ctx.beginPath()
    for (const ring of polygon) trace(ctx, ring, true)
    ctx.fill('evenodd')
    ctx.stroke()
  }

  const step = scale > 55 ? 1 : scale > 16 ? 5 : 10
  ctx.beginPath()
  for (let lon = 50; lon <= 155; lon += step) trace(ctx, [project([lon, 7]), project([lon, 62])])
  for (let lat = 10; lat <= 60; lat += step) trace(ctx, [project([50, lat]), project([155, lat])])
  ctx.strokeStyle = '#9bbdab13'
  ctx.stroke()

  ctx.beginPath()
  for (const [from, to] of (props.network?.links || [])) trace(ctx, [points.value.get(from), points.value.get(to)])
  ctx.lineWidth = scale > 20 ? 1.15 : .9
  ctx.strokeStyle = props.journey ? '#6e9d8955' : '#86c6a9aa'
  ctx.stroke()
  if (scale > 17) {
    for (const point of points.value.values()) dot(ctx, point, 1.35, '#91b7a68c')
  }

  ctx.font = '11px "Microsoft YaHei", sans-serif'
  for (const [name, point] of waterPoints) label(ctx, point, name, '#86a8a8', 0)
  for (const [name, point] of cityPoints) {
    dot(ctx, point, 2.2, '#a4bab1')
    label(ctx, point, name, '#c7d9d0')
  }
  if (!mappedRoute.value.length) return

  ctx.beginPath()
  trace(ctx, routePoints.value.map((stop) => stop.point))
  ctx.lineJoin = 'round'
  ctx.lineCap = 'round'
  ctx.strokeStyle = '#142b28'
  ctx.lineWidth = 8
  ctx.stroke()
  ctx.strokeStyle = '#c8f885'
  ctx.lineWidth = 4
  ctx.stroke()
  ctx.lineCap = 'butt'
  const lastIndex = routePoints.value.length - 1
  routePoints.value.forEach((stop, index) => {
    if (!stop.point) return
    const endpoint = index === 0 || index === lastIndex
    const active = stop.seq === props.activeStop
    dot(ctx, stop.point, active ? 9 : endpoint ? 6.5 : 4.2, active ? '#eaffc9' : '#c8f885')
    dot(ctx, stop.point, active ? 5 : endpoint ? 3.5 : 2, '#153b32')
    if (endpoint || active) {
      ctx.font = '600 12px "Microsoft YaHei", sans-serif'
      label(ctx, stop.point, stop.name, '#f4ffe9', 10, '#153b32')
    }
  })
}

function fit(projected, maxScale = 110) {
  if (!width || !height || !projected.length) return
  const x = projected.map((point) => point[0])
  const y = projected.map((point) => point[1])
  const left = Math.min(...x), right = Math.max(...x)
  const top = Math.min(...y), bottom = Math.max(...y)
  center = [(left + right) / 2, (top + bottom) / 2]
  const edge = Math.min(160, width * .28, height * .25)
  scale = Math.min(maxScale, (width - edge) / Math.max(1, right - left), (height - edge) / Math.max(1, bottom - top))
  updateMap()
}

function updateMap() {
  zoomText.value = `${(scale / minimumScale).toFixed(1)}×`
  schedulePaint()
}

function reset() {
  followView = true
  fit(overview.map(project))
  minimumScale = scale
  updateMap()
}

function fitJourney() {
  followView = true
  if (canFit.value) fit(mappedRoute.value.map((stop) => stop.point))
  else reset()
}

function resize() {
  const rect = canvas.value.getBoundingClientRect()
  width = rect.width
  height = rect.height
  pixelRatio = Math.min(window.devicePixelRatio || 1, 2)
  canvas.value.width = Math.round(width * pixelRatio)
  canvas.value.height = Math.round(height * pixelRatio)
  minimumScale = Math.min((width * .86) / 63, (height * .86) / Math.abs(project(overview[0])[1] - project(overview[1])[1]))
  if (followView) fitJourney()
  schedulePaint()
}

function zoom(factor, x = width / 2, y = height / 2) {
  followView = false
  const next = Math.max(minimumScale * .65, Math.min(330, scale * factor))
  center = [center[0] + (x - width / 2) * (1 / scale - 1 / next),
    center[1] + (y - height / 2) * (1 / scale - 1 / next)]
  scale = next
  updateMap()
}

function pan(x, y) {
  followView = false
  center = [Math.max(45, Math.min(160, center[0] - x / scale)),
    Math.max(-85, Math.min(-4, center[1] - y / scale))]
  schedulePaint()
}

function beginDrag(event) {
  if (!event.isPrimary || event.button !== 0) return
  drag = { id: event.pointerId, x: event.clientX, y: event.clientY }
  canvas.value.setPointerCapture(event.pointerId)
}

function moveDrag(event) {
  if (drag?.id !== event.pointerId) return
  pan(event.clientX - drag.x, event.clientY - drag.y)
  drag.x = event.clientX
  drag.y = event.clientY
}

function wheel(event) {
  if (event.ctrlKey || event.metaKey) return
  event.preventDefault()
  zoom(event.deltaY < 0 ? 1.17 : 1 / 1.17, event.offsetX, event.offsetY)
}

function keyboard(event) {
  const shifts = { ArrowLeft: [42, 0], ArrowRight: [-42, 0], ArrowUp: [0, 42], ArrowDown: [0, -42] }
  if (shifts[event.key]) pan(...shifts[event.key])
  else if (['+', '='].includes(event.key)) zoom(1.35)
  else if (event.key === '-') zoom(1 / 1.35)
  else if (event.key === 'Home') fitJourney()
  else return
  event.preventDefault()
}

watch(() => props.network, schedulePaint)
watch(() => props.journey, fitJourney)
watch(() => props.activeStop, (seq) => {
  const selected = routePoints.value.find((stop) => stop.seq === seq)
  if (selected?.point) {
    followView = false
    center = selected.point
  }
  schedulePaint()
})
onMounted(() => {
  observer = new ResizeObserver(resize)
  observer.observe(canvas.value)
  resize()
})
onBeforeUnmount(() => {
  observer?.disconnect()
  if (frame) cancelAnimationFrame(frame)
})
</script>

<template>
  <div class="rail-map-surface">
    <canvas ref="canvas" tabindex="0" role="img" aria-label="铁路路线图。可用方向键移动，加减键缩放，Home 键复位。"
            @pointerdown="beginDrag" @pointermove="moveDrag" @lostpointercapture="drag = undefined"
            @wheel="wheel" @keydown="keyboard"></canvas>
    <div class="rail-map-caption">
      <span class="rail-map-dot" aria-hidden="true"></span>
      {{ journey ? `${journey.trip.code} · ${journey.trip.origin} → ${journey.trip.destination}` : '铁路网络总览' }}
    </div>
    <div class="rail-map-tools" aria-label="地图控制">
      <button type="button" aria-label="放大地图" @click="zoom(1.35)">+</button>
      <button type="button" aria-label="缩小地图" @click="zoom(1 / 1.35)">−</button>
      <button type="button" aria-label="铁路网络总览" title="铁路网络总览" @click="reset">⌂</button>
      <button v-if="canFit" type="button" aria-label="定位订单路线" title="定位订单路线" @click="fitJourney">◎</button>
    </div>
    <div class="rail-map-legend">
      <span><i></i>时刻表站点连线</span>
      <span v-if="journey"><i class="legend-route"></i>订单区间</span>
      <span class="rail-map-zoom">{{ zoomText }}</span>
    </div>
  </div>
</template>
