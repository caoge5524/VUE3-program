<script setup>
import TripTimes from '@/components/TripTimes.vue'
import { useApiResource } from '@/composables/useApiResource'
import { dateTime, money, seatLabel, shortDate, ticketLabel } from '@/format'

const props = defineProps({
  orderId: { type: String, required: true },
  page: { type: Number, default: 1 },
})
const { data: order, failure, loading, reload } = useApiResource(() => `/orders/${encodeURIComponent(props.orderId)}`)
</script>

<template>
  <section class="site-width page-section">
    <div class="crumb"><RouterLink :to="{ name: 'orders', query: page > 1 ? { page } : {} }">← 返回我的订单</RouterLink></div>
    <div class="page-heading">
      <div><h1>订单详情</h1><p v-if="order">下单时间 {{ dateTime(order.created_at) }}</p></div>
      <div v-if="order" class="receipt-actions">
        <span class="status-pill">已确认</span>
        <RouterLink class="outline-link" :to="{ name: 'rail-map', query: { order: order.id } }">在地图上查看</RouterLink>
      </div>
    </div>
    <div v-if="loading" class="empty-panel" role="status">正在读取订单…</div>
    <div v-else-if="failure" class="empty-panel">
      <p role="alert">{{ failure }}</p>
      <button class="text-button accent-link" type="button" @click="reload">重试</button>
    </div>
    <template v-else>
      <div class="panel booking-trip">
        <div class="train-code"><strong>{{ order.trip.code }}</strong><span>{{ shortDate(order.trip.departure_at) }} · {{ seatLabel(order.seat_class) }}</span></div>
        <TripTimes :trip="order.trip" />
      </div>
      <div class="booking-layout">
        <section class="panel passenger-panel">
          <h2>乘客信息</h2>
          <p class="order-number">订单号 <span>{{ order.id }}</span></p>
          <ul class="manifest">
            <li v-for="(person, index) in order.passengers" :key="index">
              <strong>{{ person.name }} · {{ ticketLabel(person.ticket_type) }}</strong>
              <span>演示编号尾号 {{ person.demo_id_tail }}<template v-if="person.ticket_fen != null"> · {{ money(person.ticket_fen) }}</template></span>
            </li>
          </ul>
        </section>
        <aside class="panel price-panel" aria-label="费用明细">
          <h2>费用明细</h2>
          <dl>
            <div><dt>车票小计</dt><dd>{{ money(order.ticket_fen) }}</dd></div>
            <div><dt>保险</dt><dd>{{ money(order.insurance_fen) }}</dd></div>
            <div v-if="order.discount_fen"><dt>历史订单减免</dt><dd>− {{ money(order.discount_fen) }}</dd></div>
            <div class="price-total"><dt>合计</dt><dd>{{ money(order.total_fen) }}</dd></div>
          </dl>
        </aside>
      </div>
    </template>
  </section>
</template>
