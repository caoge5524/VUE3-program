<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute } from 'vue-router'
import RailNetworkMap from '@/components/RailNetworkMap.vue'
import { speeds } from '@/components/rail-atlas-style'
import { useApiResource } from '@/composables/useApiResource'
import { clock, dayDelta, shortDate } from '@/format'
import './rail-map.css'

const route = useRoute()
const tabs = [{ id: 'overview', name: '速览' }, { id: 'lines', name: '线路目录' },
  { id: 'stations', name: '车站索引' }, { id: 'orders', name: '我的订单' }]
const layerOptions = [
  ['labels', '线路标签'], ['stations', '车站与站名'], ['junctions', '枢纽连接'],
  ['province', '省级'], ['city', '地级'], ['county', '县级'], ['borders', '省界'],
]
const selected = shallowRef(null)
const atlas = shallowRef(null)
const activeTab = ref('overview')
const activeStop = ref(null)
const query = ref('')
const searchFocused = ref(false)
const searchIndex = ref(0)
const searchInput = ref()
const left = ref(true)
const loading = ref(true)
const loadError = ref(false)
const minSpeed = ref(0)
const roadType = ref('all')
const lineQuery = ref('')
const stationQuery = ref('')
const stationLimit = ref(45)
const orderHeading = ref()
const about = ref()
const sourcesUrl = `${import.meta.env.BASE_URL}rail-atlas/SOURCES.txt`
const enabled = ref({ speeds: speeds.map((item) => item.value), labels: true, stations: true, junctions: true,
  province: true, city: true, county: false, borders: true })
let request

const orderId = computed(() => typeof route.query.order === 'string' ? route.query.order : '')
const page = computed(() => {
  const value = Number(route.query.page)
  return Number.isSafeInteger(value) && value > 0 ? value : 1
})
const { data: orders, failure: orderFailure, loading: ordersLoading, reload: reloadOrders } =
  useApiResource(() => activeTab.value === 'orders' && !orderId.value ? `/orders?page=${page.value}` : null)
const { data: journey, failure: journeyFailure, loading: journeyLoading, reload: reloadJourney } =
  useApiResource(() => orderId.value ? `/orders/${encodeURIComponent(orderId.value)}/route` : null)

const lines = computed(() => atlas.value?.index.lines || [])
const stations = computed(() => atlas.value?.index.stations || [])
const byId = computed(() => new Map(stations.value.map((station) => [station.id, station])))
const byName = computed(() => new Map(lines.value.map((line) => [line.name, line])))
const byCode = computed(() => new Map(stations.value.filter((station) => station.tele).map((station) => [station.tele, station])))
const cityCount = computed(() => new Set(stations.value.map((station) => station.city).filter(Boolean)).size)
const counts = computed(() => lines.value.reduce((total, line) => {
  total[line.speed] = (total[line.speed] || 0) + 1
  return total
}, {}))
const filters = computed(() => ({ ...enabled.value, speeds: enabled.value.speeds.filter((value) => value >= minSpeed.value) }))
const featured = ['京沪高铁', '京广高铁', '沪昆高铁', '徐兰高铁', '陇海铁路', '兰新高铁']
const layout = computed(() => ({ left: left.value, right: !!selected.value }))
const matchingLines = computed(() => lines.value.filter((line) => filters.value.speeds.includes(line.speed)
  && matches(lineQuery.value, line.name, line.type)
  && (roadType.value === 'all' || (roadType.value === 'fast' ? line.speed >= 250 : line.speed < 250))))
const matchingStations = computed(() => stations.value.filter((station) =>
  matches(stationQuery.value, station.name, station.tele, station.py, station.abbr, station.city)))
const hits = computed(() => {
  if (!query.value.trim()) return []
  const rail = lines.value.filter((line) => matches(query.value, line.name)).slice(0, 5)
  const stops = stations.value.filter((item) => matches(query.value, item.name, item.tele, item.py, item.abbr, item.city)).slice(0, 8)
  return [...rail.map((item) => ({ kind: 'line', item })), ...stops.map((item) => ({ kind: 'station', item }))]
})
const memberships = computed(() => {
  const result = new Map()
  lines.value.forEach((line) => line.stations.forEach((id) => {
    if (!result.has(id)) result.set(id, [])
    result.get(id).push(line)
  }))
  return result
})
const detailStations = computed(() => selected.value?.kind === 'line'
  ? selected.value.item.stations.map((id) => byId.value.get(id)).filter(Boolean) : [])
const stationLines = computed(() => selected.value?.kind === 'station' ? memberships.value.get(selected.value.item.id) || [] : [])
const lastPage = computed(() => Math.max(1, Math.ceil((orders.value?.total || 0) / (orders.value?.page_size || 1))))
const displayJourney = computed(() => journey.value && ({
  ...journey.value,
  stops: journey.value.stops.map((stop) => ({ ...stop, coordinates: byCode.value.get(stop.code)?.coordinates || stop.coordinates })),
}))
const timetable = computed(() => (displayJourney.value?.stops || []).map((stop, index, list) => {
  const value = index === 0 ? stop.departure_at : stop.arrival_at
  return { ...stop, time: clock(value), since: value ? dayDelta(journey.value.trip.departure_at, value) : 0,
    kind: index === 0 ? '上车站' : index === list.length - 1 ? '下车站' : '经停站',
    timeLabel: index === 0 ? '计划出发' : '计划到达' }
}))

function matches(input, ...values) {
  const term = input.trim().toLowerCase()
  return values.some((value) => value?.toLowerCase().includes(term))
}

function fmt(value) { return Number(value).toLocaleString('zh-CN') }
function color(speed) { return speeds.find((item) => item.value === speed)?.color || '#746451' }

async function loadAtlas() {
  request?.abort()
  const controller = new AbortController()
  request = controller
  loading.value = true
  loadError.value = false
  try {
    const [index, layers] = await Promise.all(['index', 'layers'].map(async (part) => {
      const response = await fetch(`${import.meta.env.BASE_URL}rail-atlas/${part}.json`, { signal: controller.signal })
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
      return response.json()
    }))
    if (!controller.signal.aborted) atlas.value = { index, layers }
  } catch {
    if (!controller.signal.aborted) loadError.value = true
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}

function orderLink(targetPage, order = '') {
  return { name: 'rail-map', query: { ...(targetPage > 1 ? { page: targetPage } : {}), ...(order ? { order } : {}) } }
}

function switchTab(id) {
  activeTab.value = id
  left.value = true
}

function inspect(kind, id) {
  const item = kind === 'station' ? byId.value.get(id) : lines.value.find((line) => line.id === id)
  if (!item) return
  if (kind === 'line' && !filters.value.speeds.includes(item.speed)) {
    if (item.speed < minSpeed.value) minSpeed.value = 0
    if (!enabled.value.speeds.includes(item.speed)) enabled.value.speeds.push(item.speed)
  }
  selected.value = { kind, item }
  searchFocused.value = false
}

function toggleSpeed(value) {
  minSpeed.value = 0
  const existing = enabled.value.speeds
  enabled.value.speeds = existing.includes(value) ? existing.filter((speed) => speed !== value) : [...existing, value]
}

function chooseSearch(hit) {
  if (!hit) return
  inspect(hit.kind, hit.item.id)
  query.value = hit.item.name
  searchInput.value?.blur()
}

function searchKeys(event) {
  if (event.key === 'Escape') {
    searchFocused.value = false
    return
  }
  if (!hits.value.length) return
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault()
    const movement = event.key === 'ArrowDown' ? 1 : -1
    searchIndex.value = (searchIndex.value + movement + hits.value.length) % hits.value.length
    document.getElementById(`atlas-hit-${searchIndex.value}`)?.scrollIntoView({ block: 'nearest' })
  } else if (event.key === 'Enter') {
    event.preventDefault()
    chooseSearch(hits.value[searchIndex.value])
  }
}

function globalKeys(event) {
  if (event.key === '/' && !event.ctrlKey && !event.metaKey && !event.target.closest('input, textarea, select, [contenteditable]')) {
    event.preventDefault()
    left.value = true
    nextTick(() => searchInput.value?.focus())
  } else if (event.key === 'Escape' && !searchFocused.value && !about.value?.open) {
    selected.value = null
  }
}

watch(query, () => { searchIndex.value = 0 })
watch(stationQuery, () => { stationLimit.value = 45 })
watch(orderId, async (value, previous) => {
  activeStop.value = null
  if (value || previous || route.query.page) {
    switchTab('orders')
    selected.value = null
    await nextTick()
    orderHeading.value?.focus({ preventScroll: true })
  }
}, { immediate: true })
onMounted(() => { loadAtlas(); window.addEventListener('keydown', globalKeys) })
onBeforeUnmount(() => { request?.abort(); window.removeEventListener('keydown', globalKeys) })
</script>

<template>
  <section class="rail-atlas" :class="{ 'atlas-detail-open': selected }" aria-label="全国客运铁路运营图">
    <RailNetworkMap v-if="atlas" :atlas="atlas" :filters="filters" :layout="layout"
                    :journey="displayJourney" :active-stop="activeStop" :selected="selected"
                    @inspect="inspect" @select-stop="activeStop = $event" @clear="selected = null"
                    @about="about?.showModal()" />
    <div v-else class="atlas-map-placeholder">
      <span v-if="loading" role="status">正在载入离线铁路图册…</span>
      <div v-else-if="loadError" role="alert">未能载入铁路图册。 <button type="button" @click="loadAtlas">重试</button></div>
    </div>

    <aside v-if="left" class="atlas-panel" aria-label="地图控制与目录">
      <header class="atlas-masthead">
        <div class="atlas-mast-meta"><span>中国铁路图册</span>
          <button type="button" aria-label="收起地图面板" title="收起面板" @click="left = false">‹</button>
        </div>
        <h1>全国客运铁路<br><em>运营速览</em></h1>
        <p>按最高运营速度浏览线路，放大地图查看沿线车站。</p>
        <div v-if="atlas" class="atlas-stats">
          <div><strong>{{ fmt(lines.length) }}</strong><small>条线路</small></div>
          <div><strong>{{ fmt(stations.length) }}</strong><small>座车站</small></div>
          <div><strong>{{ fmt(cityCount) }}</strong><small>座城市</small></div>
        </div>
      </header>

      <div class="atlas-search">
        <div class="atlas-search-box">
          <span aria-hidden="true">⌕</span>
          <input ref="searchInput" v-model="query" placeholder="搜索线路、车站或拼音" aria-label="搜索线路、车站或拼音"
                 role="combobox" aria-autocomplete="list" aria-controls="atlas-search-results"
                 :aria-expanded="searchFocused && !!query.trim()"
                 :aria-activedescendant="searchFocused && hits.length ? `atlas-hit-${searchIndex}` : undefined"
                 autocomplete="off" @focus="searchFocused = true" @blur="searchFocused = false" @keydown="searchKeys">
          <button v-if="query" type="button" aria-label="清除搜索" @mousedown.prevent @click="query = ''; searchInput?.focus()">×</button>
          <kbd v-else>/</kbd>
        </div>
        <div v-if="searchFocused && query.trim()" id="atlas-search-results" class="atlas-results" role="listbox" aria-label="搜索结果">
          <button v-for="(hit, index) in hits" :id="`atlas-hit-${index}`" :key="`${hit.kind}:${hit.item.id}`"
                  type="button" role="option" :aria-selected="index === searchIndex" @mousedown.prevent @click="chooseSearch(hit)">
            <span>{{ hit.item.name }}</span><small>{{ hit.kind === 'line' ? `${hit.item.speed} km/h` : hit.item.tele || hit.item.city }}</small>
          </button>
          <p v-if="!hits.length">未找到匹配的线路或车站。</p>
        </div>
      </div>

      <nav class="atlas-tabs" aria-label="图册目录">
        <button v-for="tab in tabs" :key="tab.id" :aria-current="activeTab === tab.id ? 'page' : undefined"
                type="button" @click="switchTab(tab.id)">{{ tab.name }}</button>
      </nav>

      <div class="atlas-panel-body">
        <template v-if="activeTab === 'overview'">
          <h2>图层与标注</h2>
          <div class="atlas-layer-options">
            <label v-for="[key, label] in layerOptions.slice(0, 3)" :key="key"><input v-model="enabled[key]" type="checkbox">{{ label }}</label>
          </div>
          <div class="atlas-layer-options atlas-admin-options">
            <span>行政地名</span>
            <button v-for="[key, label] in layerOptions.slice(3)" :key="key" type="button"
                    :aria-pressed="enabled[key]" @click="enabled[key] = !enabled[key]">{{ label }}</button>
          </div>
          <div class="atlas-section-head"><h2>运营速度</h2><small>点击色带筛选</small></div>
          <div class="atlas-speed-options">
            <button v-for="speed in speeds" :key="speed.value" type="button" :aria-pressed="filters.speeds.includes(speed.value)"
                    :style="{ '--line-color': speed.color }" @click="toggleSpeed(speed.value)">
              <i></i><strong>{{ speed.value }}</strong><small>km/h</small><span>{{ speed.label }}</span><small>{{ counts[speed.value] || 0 }} 条</small>
            </button>
          </div>
          <div class="atlas-section-head"><h2>国家干线</h2><small>快速定位</small></div>
          <div class="atlas-featured">
            <button v-for="name in featured" :key="name" type="button" :disabled="!byName.has(name)"
                    @click="inspect('line', byName.get(name)?.id)">{{ name }} <small>{{ byName.get(name)?.speed }}</small></button>
          </div>
        </template>
        <template v-else-if="activeTab === 'lines'">
          <div class="atlas-section-head"><h2>线路目录</h2><small>{{ matchingLines.length }} 条</small></div>
          <input v-model="lineQuery" class="atlas-field" placeholder="筛选线路名称" aria-label="筛选线路名称">
          <div class="atlas-directory-filters">
            <select v-model="roadType" class="atlas-field" aria-label="线路类别">
              <option value="all">全部线路</option><option value="fast">高速 ≥ 250</option><option value="slow">普速及其他</option>
            </select>
            <select v-model.number="minSpeed" class="atlas-field" aria-label="最低运营速度">
              <option :value="0">全部速度</option><option v-for="speed in speeds" :key="speed.value" :value="speed.value">≥ {{ speed.value }} km/h</option>
            </select>
          </div>
          <ul class="atlas-directory">
            <li v-for="line in matchingLines" :key="line.id">
              <button type="button" @click="inspect('line', line.id)"><i :style="{ background: color(line.speed) }"></i><span>{{ line.name }}</span><small>{{ line.speed }} km/h</small></button>
            </li>
          </ul>
          <p v-if="!matchingLines.length" class="atlas-note">当前筛选没有线路。</p>
        </template>
        <template v-else-if="activeTab === 'stations'">
          <div class="atlas-section-head"><h2>车站索引</h2><small>{{ matchingStations.length }} 座</small></div>
          <input v-model="stationQuery" class="atlas-field" placeholder="站名、拼音或电报码" aria-label="筛选车站">
          <ul class="atlas-directory">
            <li v-for="station in matchingStations.slice(0, stationLimit)" :key="station.id">
              <button type="button" @click="inspect('station', station.id)"><span>{{ station.name }}</span><small>{{ station.city }}</small></button>
            </li>
          </ul>
          <button v-if="stationLimit < matchingStations.length" class="atlas-plain" type="button" @click="stationLimit += 45">显示更多车站</button>
          <p v-if="!matchingStations.length" class="atlas-note">未找到匹配车站。</p>
        </template>
        <template v-else>
          <RouterLink v-if="orderId" class="atlas-back" :to="orderLink(page)">← 返回订单列表</RouterLink>
          <div class="atlas-section-head"><h2 ref="orderHeading" tabindex="-1">{{ orderId ? '经停时刻' : '我的订单' }}</h2>
            <small v-if="journey">{{ journey.trip.code }} · {{ shortDate(journey.trip.departure_at) }}</small>
          </div>
          <template v-if="orderId">
            <p v-if="journeyLoading" class="atlas-note" role="status">正在读取行程…</p>
            <div v-else-if="journeyFailure" class="atlas-note" role="alert">{{ journeyFailure }} <button type="button" @click="reloadJourney">重试</button></div>
            <template v-else-if="journey">
              <p class="atlas-note atlas-order-note">红色虚线标明车票区间的经停顺序。</p>
              <ol class="atlas-order-stops">
                <li v-for="stop in timetable" :key="stop.seq">
                  <button type="button" :disabled="!stop.coordinates" :aria-pressed="activeStop === stop.seq" @click="activeStop = stop.seq">
                    <i aria-hidden="true"></i><span>{{ stop.name }}<small>{{ stop.kind }}{{ stop.coordinates ? '' : ' · 无坐标' }}</small></span>
                    <span>{{ stop.time }}<sup v-if="stop.since">+{{ stop.since }}</sup><small>{{ stop.timeLabel }}</small></span>
                  </button>
                </li>
              </ol>
            </template>
          </template>
          <template v-else>
            <p v-if="ordersLoading" class="atlas-note" role="status">正在读取订单…</p>
            <div v-else-if="orderFailure" class="atlas-note" role="alert">{{ orderFailure }} <button type="button" @click="reloadOrders">重试</button></div>
            <div v-else-if="!orders?.items.length" class="atlas-note">
              {{ orders?.total ? '此页没有订单。' : '已确认的模拟车票会显示在这里。' }}
              <RouterLink v-if="!orders?.total" :to="{ name: 'trains' }">去查车票 →</RouterLink>
            </div>
            <ul v-else class="atlas-directory atlas-orders">
              <li v-for="{ id, trip } in orders.items" :key="id">
                <RouterLink :to="orderLink(page, id)"><small>{{ trip.code }} · {{ shortDate(trip.departure_at) }}</small>
                  <strong>{{ trip.origin }} → {{ trip.destination }}</strong></RouterLink>
              </li>
            </ul>
            <nav v-if="lastPage > 1" class="atlas-order-paging" aria-label="订单分页">
              <RouterLink v-if="page > 1" :to="orderLink(page - 1)">上一页</RouterLink>
              <span>{{ page }} / {{ lastPage }}</span>
              <RouterLink v-if="page < lastPage" :to="orderLink(page + 1)">下一页</RouterLink>
            </nav>
          </template>
        </template>
      </div>
      <footer class="atlas-panel-foot"><span>线路快照 · 2026.10.18</span><button type="button" @click="about?.showModal()">数据与方法 ↗</button></footer>
    </aside>
    <button v-else type="button" class="atlas-reopen" aria-label="展开地图面板" @click="left = true">› 展开目录</button>

    <aside v-if="selected" class="atlas-detail" :style="{ '--detail-accent': selected.kind === 'line' ? color(selected.item.speed) : undefined }"
           aria-label="铁路档案">
      <div class="atlas-detail-top"><small>{{ selected.kind === 'line' ? '线路档案' : '车站档案' }}</small>
        <button type="button" aria-label="关闭档案" @click="selected = null">×</button>
      </div>
      <h2>{{ selected.item.name }}</h2>
      <template v-if="selected.kind === 'line'">
        <p>{{ selected.item.type }}</p>
        <div class="atlas-stats"><div><strong>{{ selected.item.speed }}</strong><small>最高运营 km/h</small></div>
          <div><strong>{{ detailStations.length }}</strong><small>关联车站</small></div>
          <div><strong>{{ new Set(detailStations.map((station) => station.city).filter(Boolean)).size }}</strong><small>关联城市</small></div></div>
        <div class="atlas-section-head"><h3>沿线办客车站</h3><small>按线路经行顺序</small></div>
        <ol class="atlas-directory atlas-detail-list">
          <li v-for="(station, index) in detailStations" :key="`${station.id}:${index}`">
            <button type="button" @click="inspect('station', station.id)"><small>{{ String(index + 1).padStart(2, '0') }}</small><span>{{ station.name }}</span><small>{{ station.city }}</small></button>
          </li>
        </ol>
        <p class="atlas-note">线路标注为最高运营速度，部分区段的实际运行速度可能较低。</p>
      </template>
      <template v-else>
        <p>{{ [selected.item.province, selected.item.city].filter(Boolean).join(' · ') }}</p>
        <div class="atlas-stats"><div><strong>{{ selected.item.tele || '—' }}</strong><small>电报码</small></div>
          <div><strong>{{ fmt(selected.item.rank) }}</strong><small>图定停靠</small></div>
          <div><strong>{{ stationLines.length }}</strong><small>关联线路</small></div></div>
        <div class="atlas-section-head"><h3>关联客运线路</h3></div>
        <ul class="atlas-directory atlas-detail-list">
          <li v-for="line in stationLines" :key="line.id"><button type="button" @click="inspect('line', line.id)">
            <i :style="{ background: color(line.speed) }"></i><span>{{ line.name }}</span><small>{{ line.speed }} km/h</small>
          </button></li>
        </ul>
        <p v-if="!stationLines.length" class="atlas-note">暂无关联线路资料。</p>
        <dl class="atlas-facts"><div><dt>拼音简拼</dt><dd>{{ selected.item.abbr || '—' }}</dd></div>
          <div><dt>坐标</dt><dd>{{ selected.item.coordinates.map((value) => value.toFixed(4)).join(' / ') }}</dd></div></dl>
      </template>
    </aside>

    <div class="atlas-map-footer"><span>最高运营速度</span>
      <span v-for="speed in speeds" :key="speed.value" :style="{ '--line-color': speed.color }"><i></i>{{ speed.value }} km/h</span>
      <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap</a>
      <a href="https://www.naturalearthdata.com/" target="_blank" rel="noopener">Natural Earth</a>
    </div>

    <dialog ref="about" class="atlas-about" aria-labelledby="atlas-about-title">
      <form method="dialog"><button type="submit" aria-label="关闭数据与方法">×</button></form>
      <h2 id="atlas-about-title">数据与方法</h2>
      <p>线路、速度分级与车站档案来自 rail-map-cn 的 2026-10-18 快照。线路几何源自 OpenStreetMap，按 ODbL 署名。陆地、水系和边界使用 Natural Earth，地名与铁路档案按参考项目的数据口径展示。</p>
      <p>订单高亮按购票区间的经停站顺序绘制。底图与时刻数据供实训预览。</p>
      <p><a href="https://github.com/saikewei/rail-map-cn" target="_blank" rel="noopener">查看参考项目 ↗</a>
        · <a :href="sourcesUrl" target="_blank" rel="noopener">数据来源与许可</a></p>
    </dialog>
  </section>
</template>
