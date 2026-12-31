<script setup>
// 查询页负责车站筛选、URL 同步、班次列表、经停和创建订单草稿。
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElAlert, ElButton, ElCheckbox, ElDialog, ElForm, ElFormItem, ElInput, ElOption, ElPagination, ElSelect } from 'element-plus'
import { api } from '@/api'
import { useApiResource } from '@/composables/useApiResource'
import { routeKey, useRecentRoutes } from '@/composables/useRecentRoutes'
import StationPicker from '@/components/StationPicker.vue'
import TripTimes from '@/components/TripTimes.vue'
import { clock, duration, money, railwayDate, shortDate, today } from '@/format'
import { useAuth } from '@/stores/auth'
import { categories, endpointFromQuery, trainQuery, trainRequestParams } from '@/train-search'

const route = useRoute()
const router = useRouter()
const { routes: recentRoutes, remember, clear: clearRecentRoutes } = useRecentRoutes(useAuth().user.username)
const { data: directory, loading: directoryLoading, failure: directoryFailure, reload: reloadDirectory } =
  useApiResource(() => '/rail-cities')
const form = reactive({ origin: null, destination: null, date: today(), category: '', seat: '', available: false, sort: 'departure' })
const dateShortcuts = ['今天', '明天', '后天']
const rows = ref([])
const total = ref(0)
const loading = ref(false)
const searched = ref(false)
const searchError = ref('')
const bookingError = ref('')
const reserving = ref('')
const presetBusy = ref(false)
const stopDialog = ref(false)
const stopState = reactive({ data: null, title: '', loading: false, error: '' })
const page = computed(() => {
  const value = Number(route.query.page)
  return Number.isSafeInteger(value) && value > 0 ? value : 1
})
const currentDay = ref(today())
const dayTimer = window.setInterval(() => { currentDay.value = today() }, 1000)
const quickDates = computed(() => dateShortcuts.map((label, offset) => ({
  label, date: offset === 0 ? currentDay.value : today(offset),
})))
const resultRoute = ref(null)
const historicalResults = computed(() => rows.value.length > 0
  && railwayDate(rows.value[0].departure_at) < currentDay.value)
let searchRequest
let committedQuery
let stockTimer
let stopRequest
let pendingRecentSearch

// URL 是已提交查询的来源，刷新、翻页和浏览器前进后退共用此流程。
watch(() => route.query, async (query) => {
  if (route.name !== 'trains') return
  const saveRoute = pendingRecentSearch?.path === route.fullPath
  if (saveRoute) pendingRecentSearch = null
  searchRequest?.abort()
  searchRequest = null
  committedQuery = null
  searchError.value = ''
  bookingError.value = ''
  rows.value = []
  total.value = 0
  const origin = endpointFromQuery(query, 'origin')
  const destination = endpointFromQuery(query, 'destination')
  Object.assign(form, {
    origin, destination,
    date: typeof query.date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(query.date) ? query.date : today(),
    category: categories.some(([code]) => code === query.category) ? query.category : '',
    seat: ['first', 'second'].includes(query.seat_class) ? query.seat_class : '',
    available: query.available === 'true', sort: query.sort === 'duration' ? 'duration' : 'departure',
  })
  searched.value = Boolean(origin && destination && query.date)
  if (!searched.value) {
    loading.value = false
    return
  }
  committedQuery = { params: trainRequestParams(form, page.value), origin, destination }
  await fetchResults({ saveRoute })
}, { immediate: true })

async function fetchResults({ saveRoute = false, silent = false } = {}) {
  if (!committedQuery || route.name !== 'trains') return
  const { params, origin, destination } = committedQuery
  // 静默刷新沿用上次提交的条件，避免覆盖正在编辑的表单。
  const current = new AbortController()
  searchRequest = current
  if (!silent) loading.value = true
  try {
    const result = await api(`/trains?${params}`, { signal: current.signal })
    if (searchRequest === current) {
      resultRoute.value = { origin, destination }
      rows.value = result.items
      total.value = result.total
      if (saveRoute) remember(origin, destination)
    }
  } catch (error) {
    if (!silent && searchRequest === current && error.name !== 'AbortError') searchError.value = error.message
  } finally {
    if (searchRequest === current) {
      searchRequest = null
      loading.value = false
    }
  }
}

function refreshStock() {
  if (document.hidden || searchRequest || reserving.value || searchError.value) return
  void fetchResults({ silent: true })
}

onMounted(() => {
  stockTimer = window.setInterval(refreshStock, 15000)
  document.addEventListener('visibilitychange', refreshStock)
})

async function search() {
  searchError.value = ''
  if (!form.origin || !form.destination || !form.date) {
    searchError.value = '请选择出发地、到达地和乘车日期'
    return
  }
  if ((form.origin.city && form.origin.city === form.destination.city)
      || (form.origin.id && form.origin.id === form.destination.id)) {
    searchError.value = '出发地和到达地不能相同'
    return
  }
  const target = { name: 'trains', query: trainQuery(form) }
  const recentSearch = { path: router.resolve(target).fullPath }
  pendingRecentSearch = recentSearch
  try {
    if (recentSearch.path === route.fullPath) await router.replace({ ...target, force: true })
    else await router.push(target)
  } finally {
    if (pendingRecentSearch === recentSearch) pendingRecentSearch = null
  }
}

function reuseRoute({ origin, destination }) {
  Object.assign(form, { origin, destination, date: today() })
  return search()
}

function swap() {
  const from = form.origin
  form.origin = form.destination
  form.destination = from
}

async function preset() {
  presetBusy.value = true
  try {
    const pair = await Promise.all(['北京西', '长沙南'].map(async (keyword) => {
      const options = await api(`/stations?${new URLSearchParams({ keyword })}`)
      return options.find((station) => station.name === keyword)
    }))
    Object.assign(form, { origin: pair[0], destination: pair[1], date: today(), category: '', seat: '', available: false })
    await search()
  } catch (error) {
    searchError.value = error.message
  } finally {
    presetBusy.value = false
  }
}

function changePage(value) {
  router.push({ name: 'trains', query: { ...route.query, page: String(value) } })
}

// 经停与草稿均按所选运行班次请求，不与查询分页状态混用。
async function showStops(row) {
  stopRequest?.abort()
  const current = new AbortController()
  stopRequest = current
  Object.assign(stopState, { data: null, title: `${row.code} 沿途经停`, loading: true, error: '' })
  stopDialog.value = true
  try {
    const data = await api(`/runs/${row.run_id}/stops`, { signal: current.signal })
    if (stopRequest === current) stopState.data = data
  } catch (error) {
    if (stopRequest === current && error.name !== 'AbortError') stopState.error = error.message
  } finally {
    if (stopRequest === current) stopState.loading = false
  }
}

async function reserve(row, seat) {
  if (reserving.value) return
  currentDay.value = today()
  if (historicalResults.value) return
  bookingError.value = ''
  reserving.value = `${row.run_id}-${row.from_seq}-${row.to_seq}-${seat.seat_class}`
  try {
    const draft = await api('/booking-drafts', { method: 'POST', body: {
      run_id: row.run_id, from_seq: row.from_seq, to_seq: row.to_seq, seat_class: seat.seat_class,
    } })
    await router.push({ name: 'booking', params: { draftId: draft.id } })
  } catch (error) {
    bookingError.value = error.message
    if (error.status === 409 && !searchRequest) void fetchResults({ silent: true })
  } finally {
    reserving.value = ''
  }
}

onBeforeUnmount(() => {
  window.clearInterval(stockTimer)
  document.removeEventListener('visibilitychange', refreshStock)
  window.clearInterval(dayTimer)
  searchRequest?.abort()
  searchRequest = null
  stopRequest?.abort()
})
</script>

<template>
  <section class="site-width page-section">
    <div class="page-heading search-heading">
      <div><h1>车票查询</h1><p>选择铁路城市或具体车站，查询直达班次。</p></div>
      <span class="source-note">公开时刻表快照 · 演示班次</span>
    </div>
    <div class="panel search-panel">
      <ElForm :model="form" label-position="top" @submit.prevent="search">
        <div class="search-fields">
          <ElFormItem label="出发地"><StationPicker v-model="form.origin" label="出发地" :directory="directory" :loading="directoryLoading" :failure="directoryFailure" /></ElFormItem>
          <button class="swap-button" type="button" aria-label="交换出发地和到达地" @click="swap">⇄</button>
          <ElFormItem label="到达地"><StationPicker v-model="form.destination" label="到达地" :directory="directory" :loading="directoryLoading" :failure="directoryFailure" /></ElFormItem>
          <ElFormItem label="乘车日期">
            <ElInput v-model="form.date" type="date" aria-label="乘车日期" />
          </ElFormItem>
          <ElButton class="search-button" size="large" type="primary" native-type="submit" :loading="loading">查询车票</ElButton>
        </div>
        <div class="filter-fields">
          <ElSelect v-model="form.category" clearable placeholder="全部车次" aria-label="车次类型">
            <ElOption v-for="[key, label] in categories" :key="key" :value="key" :label="label" />
          </ElSelect>
          <ElSelect v-model="form.seat" clearable placeholder="全部席别" aria-label="席别筛选">
            <ElOption value="second" label="二等座" /><ElOption value="first" label="一等座" />
          </ElSelect>
          <ElSelect v-model="form.sort" aria-label="排序方式">
            <ElOption value="departure" label="按出发时间" /><ElOption value="duration" label="按历时" />
          </ElSelect>
          <ElCheckbox v-model="form.available" label="只看有票" />
          <button class="text-button accent-link preset-button" type="button" :disabled="presetBusy" @click="preset">试查 北京西 → 长沙南</button>
        </div>
        <div class="search-shortcuts" role="group" aria-label="快捷选择日期">
          <span>快捷日期</span>
          <button v-for="option in quickDates" :key="option.label" class="search-chip" type="button"
                  :aria-pressed="form.date === option.date" @click="form.date = option.date">{{ option.label }}</button>
        </div>
      </ElForm>
      <div v-if="recentRoutes.length" class="search-shortcuts" role="group" aria-label="最近查询">
        <span>最近查询</span>
        <button v-for="entry in recentRoutes" :key="routeKey(entry)" class="search-chip" type="button"
                :aria-label="`今天查询 ${entry.origin.name} 到 ${entry.destination.name}`" @click="reuseRoute(entry)">
          {{ entry.origin.name }} → {{ entry.destination.name }}
        </button>
        <button class="text-button recent-clear" type="button" aria-label="清空最近查询" @click="clearRecentRoutes">清空</button>
      </div>
    </div>

    <p v-if="directoryFailure" class="form-alert" role="alert">铁路城市目录加载失败。 <button class="text-button accent-link" type="button" @click="reloadDirectory">重试</button></p>
    <ElAlert v-if="searchError" class="form-alert" :title="searchError" type="error" :closable="false" show-icon />
    <ElAlert v-if="bookingError" class="form-alert" :title="bookingError" type="warning" :closable="false" show-icon />
    <div v-if="loading" class="empty-panel" role="status">正在查询班次…</div>
    <div v-else-if="!searchError && !rows.length" class="empty-panel">
      <h2>{{ searched ? '当天没有匹配的班次' : '选择出发地和到达地' }}</h2>
      <p>{{ searched ? '可以更换日期，或放宽车次和席别条件。' : '城市按拼音分组，支持输入城市名、车站名、拼音或电报码。' }}</p>
    </div>
    <template v-else-if="rows.length">
      <div class="results-heading"><h2>{{ resultRoute.origin.name }} → {{ resultRoute.destination.name }}</h2><span>{{ shortDate(rows[0].departure_at) }} · {{ total }} 个班次</span></div>
      <ElAlert v-if="historicalResults" class="form-alert" title="这些班次的乘车日期已过。请选择今天或之后的日期预订。" type="info" :closable="false" show-icon />
      <ul class="train-results">
        <li v-for="row in rows" :key="`${row.run_id}-${row.from_seq}-${row.to_seq}`" class="train-row panel">
          <div class="train-code"><strong>{{ row.code }}</strong><button class="text-button accent-link" type="button" @click="showStops(row)">沿途经停</button></div>
          <TripTimes :trip="row" :elapsed="duration(row.duration_minutes)" />
          <div class="seat-list">
            <div v-for="seat in row.seats" :key="seat.seat_class" class="seat-row">
              <div><strong>{{ seat.label }}</strong><small :class="{ 'sold-out': !seat.remaining }">{{ seat.remaining ? `余 ${seat.remaining} 张` : '售罄' }}</small></div>
              <span>{{ money(seat.fare_fen) }}</span>
              <ElButton size="small" type="primary" :disabled="historicalResults || !seat.remaining || Boolean(reserving)"
                        :loading="reserving === `${row.run_id}-${row.from_seq}-${row.to_seq}-${seat.seat_class}`"
                        :aria-label="`${historicalResults ? '已过期' : '预订'} ${row.code} ${seat.label}`"
                        @click="reserve(row, seat)">{{ historicalResults ? '已过期' : '预订' }}</ElButton>
            </div>
          </div>
        </li>
      </ul>
      <ElPagination v-if="total > 12" class="pagination" layout="prev, pager, next" :current-page="page"
                    :page-size="12" :total="total" @current-change="changePage" />
    </template>
    <ElDialog v-model="stopDialog" :title="stopState.title" width="min(580px, calc(100vw - 32px))" @close="stopRequest?.abort()">
      <p v-if="stopState.loading" role="status">正在读取时刻表…</p>
      <ElAlert v-else-if="stopState.error" :title="stopState.error" type="error" :closable="false" />
      <template v-else-if="stopState.data">
        <p class="muted">{{ stopState.data.source_label }} · 计划时刻</p>
        <table class="stop-table">
          <thead><tr><th scope="col">车站</th><th scope="col">计划到达</th><th scope="col">计划出发</th><th scope="col">预计到达</th></tr></thead>
          <tbody>
            <tr v-for="stop in stopState.data.stops" :key="stop.seq">
              <th scope="row">{{ stop.station }}</th>
              <td>{{ clock(stop.scheduled_arrival_at) }}</td><td>{{ clock(stop.scheduled_departure_at) }}</td>
              <td>{{ clock(stop.estimated_arrival_at) }}</td>
            </tr>
          </tbody>
        </table>
      </template>
    </ElDialog>
  </section>
</template>
