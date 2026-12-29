<script setup>
// 查询页负责车站筛选、URL 同步、班次列表、经停和创建订单草稿。
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElAlert, ElButton, ElCheckbox, ElDialog, ElForm, ElFormItem, ElInput, ElOption, ElPagination, ElSelect } from 'element-plus'
import { api } from '@/api'
import { useApiResource } from '@/composables/useApiResource'
import StationPicker from '@/components/StationPicker.vue'
import TripTimes from '@/components/TripTimes.vue'
import { clock, duration, money, railwayDate, shortDate, today } from '@/format'

const route = useRoute()
const router = useRouter()
const { data: directory, loading: directoryLoading, failure: directoryFailure, reload: reloadDirectory } =
  useApiResource(() => '/rail-cities')
const form = reactive({ origin: null, destination: null, date: today(), category: '', seat: '', available: false, sort: 'departure' })
const categories = [['G', 'G 高铁'], ['D', 'D 动车'], ['C', 'C 城际']]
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
const page = computed(() => Math.max(1, Number(route.query.page) || 1))
const currentDay = ref(today())
const dayTimer = window.setInterval(() => { currentDay.value = today() }, 1000)
const historicalResults = computed(() => rows.value.length > 0
  && railwayDate(rows.value[0].departure_at) < currentDay.value)
let searchRequest
let stopRequest

function endpointFromQuery(id, name, city) {
  if (typeof city === 'string' && city) return { city, name: city }
  const numeric = Number(id)
  if (!Number.isSafeInteger(numeric) || numeric < 1) return null
  return { id: numeric, name: typeof name === 'string' && name ? name : `车站 ${numeric}` }
}

// URL 是已提交查询的来源，刷新、翻页和浏览器前进后退共用此流程。
watch(() => route.query, async (query) => {
  if (route.name !== 'trains') return
  searchRequest?.abort()
  searchError.value = ''
  bookingError.value = ''
  rows.value = []
  total.value = 0
  Object.assign(form, {
    origin: endpointFromQuery(query.origin, query.origin_name, query.origin_city),
    destination: endpointFromQuery(query.destination, query.destination_name, query.destination_city),
    date: typeof query.date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(query.date) ? query.date : today(),
    category: categories.some(([code]) => code === query.category) ? query.category : '',
    seat: ['first', 'second'].includes(query.seat_class) ? query.seat_class : '',
    available: query.available === 'true', sort: query.sort === 'duration' ? 'duration' : 'departure',
  })
  searched.value = Boolean(form.origin && form.destination && query.date)
  if (!searched.value) {
    loading.value = false
    return
  }
  // 取消上一轮请求，避免旧结果覆盖新的筛选条件。
  const current = new AbortController()
  searchRequest = current
  loading.value = true
  try {
    const params = new URLSearchParams({
      date: form.date,
      available: form.available, sort: form.sort, page: Math.min(page.value, 1000),
    })
    for (const name of ['origin', 'destination']) {
      const point = form[name]
      params.set(point.city ? `${name}_city` : name, point.city || point.id)
    }
    if (form.category) params.set('category', form.category)
    if (form.seat) params.set('seat_class', form.seat)
    const result = await api(`/trains?${params}`, { signal: current.signal })
    if (searchRequest === current) {
      rows.value = result.items
      total.value = result.total
    }
  } catch (error) {
    if (searchRequest === current && error.name !== 'AbortError') searchError.value = error.message
  } finally {
    if (searchRequest === current) loading.value = false
  }
}, { immediate: true })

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
  const query = {
    date: form.date, sort: form.sort,
  }
  for (const name of ['origin', 'destination']) {
    const point = form[name]
    if (point.city) query[`${name}_city`] = point.city
    else Object.assign(query, { [name]: String(point.id), [`${name}_name`]: point.name })
  }
  if (form.category) query.category = form.category
  if (form.seat) query.seat_class = form.seat
  if (form.available) query.available = 'true'
  if (router.resolve({ name: 'trains', query }).fullPath === route.fullPath) {
    await router.replace({ name: 'trains', query, force: true })
  } else {
    await router.push({ name: 'trains', query })
  }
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
  } finally {
    reserving.value = ''
  }
}

onBeforeUnmount(() => {
  window.clearInterval(dayTimer)
  searchRequest?.abort()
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
      </ElForm>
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
      <div class="results-heading"><h2>{{ form.origin.name }} → {{ form.destination.name }}</h2><span>{{ shortDate(rows[0].departure_at) }} · {{ total }} 个班次</span></div>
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
