<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import RailNetworkMap from '@/components/RailNetworkMap.vue'
import { useApiResource } from '@/composables/useApiResource'
import { clock, dayDelta, shortDate } from '@/format'
import './rail-map.css'

const route = useRoute()
const router = useRouter()
const heading = ref()
const activeStop = ref(null)
const orderId = computed(() => typeof route.query.order === 'string' ? route.query.order : '')
const page = computed(() => {
  const value = typeof route.query.page === 'string' ? Number(route.query.page) : 1
  return Number.isSafeInteger(value) && value > 0 ? value : 1
})
const { data: orders, failure: orderFailure, loading: ordersLoading, reload: reloadOrders } =
  useApiResource(() => `/orders?page=${page.value}`)
const { data: network, failure: networkFailure, reload: reloadNetwork } = useApiResource(() => '/rail-map')
const { data: journey, failure: journeyFailure, loading: journeyLoading, reload: reloadJourney } =
  useApiResource(() => orderId.value ? `/orders/${encodeURIComponent(orderId.value)}/route` : null)

const lastPage = computed(() => Math.max(1, Math.ceil((orders.value?.total || 0) / (orders.value?.page_size || 1))))
const missing = computed(() => journey.value?.stops.filter((stop) => !stop.coordinates).length || 0)
const timetable = computed(() => (journey.value?.stops || []).map((stop, index, stops) => {
  const value = index === 0 ? stop.departure_at : stop.arrival_at
  return {
    ...stop, time: clock(value), days: value ? dayDelta(journey.value.trip.departure_at, value) : 0,
    kind: index === 0 ? '上车站' : index === stops.length - 1 ? '下车站' : '经停站',
    timeLabel: index === 0 ? '计划出发' : '计划到达',
  }
}))

function mapLink(targetPage, order = '') {
  return { name: 'rail-map', query: { ...(targetPage > 1 ? { page: targetPage } : {}), ...(order ? { order } : {}) } }
}

watch(orderId, async () => {
  activeStop.value = null
  await nextTick()
  heading.value?.focus({ preventScroll: true })
})

function selectStop(stop) {
  activeStop.value = stop.seq
}
</script>

<template>
  <section class="site-width page-section rail-map-page">
    <div class="page-heading">
      <div><h1>铁路路线图</h1><p>选择一张车票，在地图上查看乘车区间和经停时刻。</p></div>
      <RouterLink class="outline-link" :to="{ name: 'trains' }">查询车票 <span aria-hidden="true">→</span></RouterLink>
    </div>
    <div class="rail-map-layout">
      <aside class="rail-map-sidebar panel" aria-labelledby="rail-sidebar-title">
        <div class="rail-sidebar-header">
          <RouterLink v-if="orderId" class="rail-back" :to="mapLink(page)">← 返回订单</RouterLink>
          <h2 id="rail-sidebar-title" ref="heading" tabindex="-1">{{ orderId ? '经停时刻' : '我的订单' }}</h2>
          <p v-if="journey">{{ shortDate(journey.trip.departure_at) }} · {{ journey.trip.code }} · {{ journey.stops.length }} 站</p>
          <p v-else-if="!orderId && orders">{{ orders.total }} 张已确认订单</p>
        </div>
        <div class="rail-sidebar-body">
          <template v-if="orderId">
            <p v-if="journeyLoading" class="rail-state" role="status">正在读取行程…</p>
            <div v-else-if="journeyFailure" class="rail-state">
              <p role="alert">{{ journeyFailure }}</p>
              <button class="text-button accent-link" type="button" @click="reloadJourney">重试</button>
            </div>
            <template v-else-if="journey">
              <p v-if="missing" class="rail-missing">{{ missing }} 个车站缺少坐标，地图仅绘制可定位的连续区间。</p>
              <ol class="rail-stops">
                <li v-for="stop in timetable" :key="stop.seq">
                  <button class="rail-stop" type="button" :disabled="!stop.coordinates" :aria-pressed="activeStop === stop.seq"
                          @click="selectStop(stop)">
                    <span class="rail-stop-dot" aria-hidden="true"></span>
                    <span class="rail-stop-name">{{ stop.name }}<small>{{ stop.kind }}{{ stop.coordinates ? '' : ' · 无坐标' }}</small></span>
                    <span class="rail-stop-time">{{ stop.time }}<sup v-if="stop.days">+{{ stop.days }}</sup><small>{{ stop.timeLabel }}</small></span>
                  </button>
                </li>
              </ol>
            </template>
          </template>
          <template v-else>
            <p v-if="ordersLoading" class="rail-state" role="status">正在读取订单…</p>
            <div v-else-if="orderFailure" class="rail-state">
              <p role="alert">{{ orderFailure }}</p>
              <button class="text-button accent-link" type="button" @click="reloadOrders">重试</button>
            </div>
            <div v-else-if="!orders?.items.length" class="rail-state">
              <strong>{{ orders?.total ? '这一页没有订单' : '还没有已确认订单' }}</strong>
              <p v-if="!orders?.total">确认车票后，行程会出现在这里。</p>
              <RouterLink v-if="orders?.total" class="action-link" :to="mapLink(lastPage)">返回最后一页</RouterLink>
              <RouterLink v-else class="action-link" :to="{ name: 'trains' }">去查车票 →</RouterLink>
            </div>
            <ul v-else class="rail-order-list">
              <li v-for="{ id, trip } in orders.items" :key="id">
                <RouterLink class="rail-order" :to="mapLink(page, id)">
                  <span class="rail-order-meta"><strong>{{ trip.code }}</strong><span>{{ shortDate(trip.departure_at) }} · {{ clock(trip.departure_at) }}</span></span>
                  <span class="rail-order-trip">{{ trip.origin }} <span aria-hidden="true">→</span> {{ trip.destination }}</span>
                </RouterLink>
              </li>
            </ul>
          </template>
        </div>
        <nav v-if="!orderId && !ordersLoading && !orderFailure && lastPage > 1" class="rail-paging" aria-label="订单分页">
          <RouterLink v-if="page > 1" class="text-button accent-link" :to="mapLink(page - 1)">上一页</RouterLink>
          <span>{{ page }} / {{ lastPage }}</span>
          <RouterLink v-if="page < lastPage" class="text-button accent-link" :to="mapLink(page + 1)">下一页</RouterLink>
        </nav>
      </aside>
      <div class="rail-map-column">
        <RailNetworkMap :network="network" :journey="journey" :active-stop="activeStop" />
        <div class="rail-map-foot">
          <span>路线按时刻表的相邻车站绘制 · 底图 Natural Earth</span>
          <span v-if="networkFailure" role="alert">铁路网络加载失败 <button class="text-button accent-link" type="button" @click="reloadNetwork">重试</button></span>
          <span v-else-if="network">{{ network.stations.length.toLocaleString() }} 个可定位车站</span>
          <span v-else role="status">正在加载铁路网络…</span>
        </div>
      </div>
    </div>
  </section>
</template>
