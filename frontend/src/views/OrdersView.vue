<script setup>
import { computed, ref, watch } from 'vue'
import { ElAlert, ElButton, ElPagination } from 'element-plus'
import { useRouter } from 'vue-router'
import { api } from '@/api'
import TripTimes from '@/components/TripTimes.vue'
import { useApiResource } from '@/composables/useApiResource'
import { money, railwayDate, seatLabel, shortDate, today } from '@/format'

const props = defineProps({ page: { type: Number, default: 1 }, pending: Boolean })
const router = useRouter()
const routeName = computed(() => props.pending ? 'pending-orders' : 'orders')
const { data, failure, loading, reload } = useApiResource(() => `/${routeName.value}?page=${props.page}`)
const paying = ref('')
const paymentError = ref('')
const failedOrder = ref('')
const currentDay = computed(() => data.value?.railway_today || today())

const pageCount = computed(() => Math.max(1, Math.ceil((data.value?.total || 0) / (data.value?.page_size || 1))))

function goToPage(page) {
  router.push({ name: routeName.value, query: page === 1 ? {} : { page } })
}

function expired(order) {
  return railwayDate(order.trip.departure_at) < currentDay.value
}

async function pay(order) {
  if (paying.value || expired(order)) return
  paying.value = order.id
  failedOrder.value = ''
  paymentError.value = ''
  try {
    await api(`/pending-orders/${encodeURIComponent(order.id)}/pay`, { method: 'POST' })
    await router.push({ name: 'orders' })
  } catch (error) {
    failedOrder.value = order.id
    paymentError.value = error.message
  } finally {
    paying.value = ''
  }
}

watch(() => props.page, () => { paymentError.value = '' })
</script>

<template>
  <section class="site-width page-section">
    <div class="page-heading">
      <div>
        <h1>{{ pending ? '等待支付' : '我的订单' }}</h1>
        <p>{{ pending ? '待支付订单的余票以支付时为准。' : '查看已支付的模拟车票和费用明细。' }}</p>
      </div>
      <RouterLink class="primary-link" :to="{ name: 'trains' }">查询车票 <span aria-hidden="true">→</span></RouterLink>
    </div>
    <div v-if="loading" class="empty-panel" role="status">正在读取订单…</div>
    <div v-else-if="failure" class="empty-panel">
      <p role="alert">{{ failure }}</p>
      <button class="text-button accent-link" type="button" @click="reload">重试</button>
    </div>
    <div v-else-if="!data.items.length" class="empty-panel">
      <h2>{{ data.total ? '这一页没有订单' : pending ? '没有待支付订单' : '还没有订单' }}</h2>
      <button v-if="data.total" class="text-button accent-link" type="button" @click="goToPage(pageCount)">返回最后一页</button>
      <RouterLink v-else class="action-link" :to="{ name: 'trains' }">去查车票</RouterLink>
    </div>
    <template v-else>
      <ul class="order-list">
        <li v-for="order in data.items" :key="order.id" class="panel order-card">
          <div class="order-card-top">
            <span>{{ shortDate(order.trip.departure_at) }}出发</span>
            <span class="status-pill" :class="{ 'status-pending': pending }">{{ pending ? (expired(order) ? '乘车日期已过' : '待支付') : '已支付' }}</span>
          </div>
          <div class="order-card-body">
            <div class="train-code"><strong>{{ order.trip.code }}</strong><span>{{ seatLabel(order.seat_class) }}</span></div>
            <TripTimes :trip="order.trip" />
            <div class="order-card-action">
              <strong>{{ money(order.total_fen) }}</strong>
              <ElButton v-if="pending" type="primary" :disabled="Boolean(paying) || expired(order)" :loading="paying === order.id"
                        @click="pay(order)">模拟支付</ElButton>
              <RouterLink v-else class="outline-link" :aria-label="`查看 ${order.trip.code} 订单 ${order.id} 的详情`"
                          :to="{ name: 'order', params: { orderId: order.id }, query: page > 1 ? { page } : {} }">查看详情</RouterLink>
            </div>
          </div>
          <ElAlert v-if="paymentError && failedOrder === order.id" class="order-payment-error"
                   :title="paymentError" type="warning" :closable="false" show-icon />
        </li>
      </ul>
      <ElPagination v-if="pageCount > 1" class="pagination" layout="prev, pager, next" :pager-count="5"
                    :current-page="page" :page-size="data.page_size" :total="data.total" @current-change="goToPage" />
    </template>
  </section>
</template>
