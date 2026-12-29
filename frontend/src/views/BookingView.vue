<script setup>
// 按草稿 ID 展示行程、乘客和费用预览，成功后在同一路由显示订单。
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElAlert, ElButton, ElCheckbox, ElForm, ElFormItem, ElInput, ElOption, ElSelect } from 'element-plus'
import { api } from '@/api'
import { clock, dayDelta, money, railwayDate, shortDate } from '@/format'

const route = useRoute()
const draft = ref(null)
const loading = ref(true)
const busy = ref(false)
const failure = ref('')
const formRef = ref()
const remaining = ref(0)
const form = reactive({ seat_class: '', insurance: false, passengers: [{ name: '', demo_id: '' }] })
const idRule = { pattern: /^DEMO[0-9]{6}$/, message: '请输入 DEMO 加六位数字', trigger: 'blur' }
const nameRule = { required: true, whitespace: true, min: 2, message: '请输入至少两个字符的姓名', trigger: 'blur' }
let timer
let request

const selected = computed(() => draft.value?.seats.find((seat) => seat.seat_class === form.seat_class))
// 费用预览使用服务端返回的规则，订单实际金额以提交响应为准。
const breakdown = computed(() => {
  const rules = draft.value?.pricing
  if (!rules || !selected.value) return { ticket: 0, insurance: 0, discount: 0, total: 0 }
  const count = form.passengers.length
  const ticket = selected.value.fare_fen * count
  const insurance = form.insurance ? rules.insurance_fen_per_person * count : 0
  const discount = ticket >= rules.discount_min_fen ? rules.discount_fen : 0
  return { ticket, insurance, discount, total: Math.max(0, ticket + insurance - discount) }
})
const countdown = computed(() => [Math.floor(remaining.value / 60), remaining.value % 60]
  .map((part) => String(part).padStart(2, '0')).join(':'))
const returnQuery = computed(() => {
  const trip = draft.value?.trip
  if (!trip) return {}
  return {
    origin: String(trip.origin_id), destination: String(trip.destination_id),
    origin_name: trip.origin, destination_name: trip.destination, date: railwayDate(trip.departure_at),
  }
})

function startTimer(data) {
  clearInterval(timer)
  // 以服务端时间差为基准，后续用单调时钟计算已过时长。
  const atLoad = performance.now()
  const milliseconds = Date.parse(data.expires_at) - Date.parse(data.server_time)
  function update() {
    remaining.value = Math.max(0, Math.ceil((milliseconds - (performance.now() - atLoad)) / 1000))
    if (!remaining.value) clearInterval(timer)
  }
  if (!data.order) {
    timer = setInterval(update, 250)
    update()
  }
}

watch(() => route.params.draftId, async (id) => {
  if (!id) return
  request?.abort()
  clearInterval(timer)
  const active = new AbortController()
  request = active
  loading.value = true
  failure.value = ''
  draft.value = null
  Object.assign(form, { seat_class: '', insurance: false, passengers: [{ name: '', demo_id: '' }] })
  try {
    const data = await api(`/booking-drafts/${encodeURIComponent(id)}`, { signal: active.signal })
    if (request === active) {
      draft.value = data
      form.seat_class = data.seat_class
      startTimer(data)
    }
  } catch (error) {
    if (request === active && error.name !== 'AbortError') failure.value = error.message
  } finally {
    if (request === active) loading.value = false
  }
}, { immediate: true })

function addPassenger() {
  if (form.passengers.length < 5) form.passengers.push({ name: '', demo_id: '' })
}

function fillDemo() {
  const names = ['林小舟', '周远行', '李星河', '许明月', '陈南山']
  form.passengers.forEach((passenger, index) => {
    passenger.name = names[index]
    passenger.demo_id = `DEMO${String(index + 1).padStart(6, '0')}`
  })
  formRef.value.clearValidate()
}

async function submit() {
  if (busy.value || !remaining.value || !(await formRef.value.validate().catch(() => false))) return
  if (!selected.value || selected.value.remaining < form.passengers.length) {
    failure.value = '该席别余票不足，请选择其他席别或减少人数'
    return
  }
  busy.value = true
  failure.value = ''
  const active = draft.value
  try {
    const order = await api(`/booking-drafts/${active.id}/submit`, { method: 'POST', body: {
      seat_class: form.seat_class, insurance: form.insurance, passengers: form.passengers,
    } })
    if (draft.value === active) {
      active.order = order
      clearInterval(timer)
    }
  } catch (error) {
    if (draft.value === active) {
      failure.value = error.message
      if (error.status === 410) remaining.value = 0
    }
  } finally {
    busy.value = false
  }
}

onBeforeUnmount(() => {
  clearInterval(timer)
  request?.abort()
})
</script>

<template>
  <section class="site-width page-section">
    <div class="crumb"><RouterLink :to="{ name: 'trains', query: returnQuery }">← 返回车票查询</RouterLink></div>
    <div v-if="loading" class="empty-panel" role="status">正在读取订单…</div>
    <div v-else-if="!draft" class="empty-panel" role="alert"><h1>{{ failure || '订单不可用' }}</h1></div>
    <template v-else>
      <div class="page-heading">
        <div><h1>{{ draft.order ? '模拟订单已确认' : '填写订单' }}</h1><p>{{ draft.trip.source_label }} · 演示班次</p></div>
        <div v-if="!draft.order" class="timer" :class="{ 'timer-expired': !remaining }">
          <span>{{ remaining ? '提交剩余时间' : '草稿已超时' }}</span><strong>{{ countdown }}</strong>
        </div>
      </div>
      <div class="panel booking-trip">
        <div class="train-code"><strong>{{ draft.trip.code }}</strong><span>{{ shortDate(draft.trip.departure_at) }}</span></div>
        <div class="train-times">
          <div><strong>{{ clock(draft.trip.departure_at) }}</strong><span>{{ draft.trip.origin }}</span></div>
          <div class="duration"><i aria-hidden="true"></i></div>
          <div><strong>{{ clock(draft.trip.arrival_at) }}<sup v-if="dayDelta(draft.trip.departure_at, draft.trip.arrival_at)">+{{ dayDelta(draft.trip.departure_at, draft.trip.arrival_at) }}</sup></strong><span>{{ draft.trip.destination }}</span></div>
        </div>
      </div>
      <div v-if="draft.order" class="panel receipt" role="status">
        <h2>订单详情</h2><p class="order-number">订单号 {{ draft.order.id }}</p>
        <ul><li v-for="(person, index) in draft.order.passengers" :key="index">{{ person.name }} · 编号尾号 {{ person.demo_id_tail }}</li></ul>
        <p class="receipt-price">订单合计 <strong>{{ money(draft.order.total_fen) }}</strong></p>
        <RouterLink class="action-link" :to="{ name: 'trains', query: returnQuery }">继续查询车票</RouterLink>
      </div>
      <div v-else class="booking-layout">
        <ElForm ref="formRef" class="panel passenger-panel" :model="form" label-position="top" @submit.prevent="submit">
          <div class="section-heading"><h2>乘客与席别</h2><button class="text-button accent-link" type="button" :disabled="busy" @click="fillDemo">填入虚构乘客</button></div>
          <ElFormItem label="席别">
            <ElSelect v-model="form.seat_class" :disabled="busy" aria-label="席别">
              <ElOption v-for="seat in draft.seats" :key="seat.seat_class" :value="seat.seat_class" :disabled="!seat.remaining"
                        :label="`${seat.label} · ${seat.remaining ? `余 ${seat.remaining} 张` : '售罄'}`" />
            </ElSelect>
          </ElFormItem>
          <div v-for="(person, index) in form.passengers" :key="index" class="passenger-row">
            <ElFormItem :label="`乘客 ${index + 1} 姓名`" :prop="`passengers.${index}.name`" :rules="nameRule">
              <ElInput v-model="person.name" maxlength="40" :disabled="busy" placeholder="虚构姓名" />
            </ElFormItem>
            <ElFormItem label="演示编号" :prop="`passengers.${index}.demo_id`" :rules="[{ required: true, message: '请输入演示编号' }, idRule]">
              <ElInput v-model="person.demo_id" maxlength="10" :disabled="busy" placeholder="DEMO000001" />
            </ElFormItem>
            <button v-if="form.passengers.length > 1" type="button" class="text-button remove-passenger" :disabled="busy"
                    :aria-label="`移除乘客 ${index + 1}`" @click="form.passengers.splice(index, 1)">移除</button>
          </div>
          <button class="text-button accent-link" type="button" :disabled="busy || form.passengers.length >= 5" @click="addPassenger">＋ 添加乘客</button>
          <div class="insurance-field"><ElCheckbox v-model="form.insurance" :disabled="busy">添加演示保险（{{ money(draft.pricing.insurance_fen_per_person) }}/人）</ElCheckbox></div>
          <ElAlert v-if="failure" class="form-alert" :title="failure" type="warning" :closable="false" show-icon />
          <ElAlert v-if="!remaining && !failure" class="form-alert" title="订单草稿已超时，请返回查询页重新预订。" type="warning" :closable="false" />
          <ElButton size="large" type="primary" native-type="submit" :disabled="!remaining || !selected?.remaining" :loading="busy">确认模拟订单</ElButton>
        </ElForm>
        <aside class="panel price-panel" aria-label="费用明细">
          <h2>费用明细</h2>
          <dl>
            <div><dt>车票 × {{ form.passengers.length }}</dt><dd>{{ money(breakdown.ticket) }}</dd></div>
            <div><dt>保险</dt><dd>{{ money(breakdown.insurance) }}</dd></div>
            <div><dt>优惠</dt><dd>{{ breakdown.discount ? '− ' : '' }}{{ money(breakdown.discount) }}</dd></div>
            <div class="price-total"><dt>合计</dt><dd>{{ money(breakdown.total) }}</dd></div>
          </dl>
          <p>演示规则：票价满 {{ money(draft.pricing.discount_min_fen) }} 减 {{ money(draft.pricing.discount_fen) }}。</p>
        </aside>
      </div>
    </template>
  </section>
</template>
