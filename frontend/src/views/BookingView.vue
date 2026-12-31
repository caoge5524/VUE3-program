<script setup>
// 录入乘客并选择立即支付或稍后支付。
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElAlert, ElButton, ElCheckbox, ElForm, ElFormItem, ElInput, ElOption, ElSelect } from 'element-plus'
import { api } from '@/api'
import TripTimes from '@/components/TripTimes.vue'
import { money, railwayDate, shortDate, ticketLabel, ticketTypes } from '@/format'

const route = useRoute()
const router = useRouter()
const draft = ref(null)
const loading = ref(true)
const busy = ref(false)
const failure = ref('')
const formRef = ref()
const remaining = ref(0)
const pastTravelDate = ref(false)
let passengerKey = 0
const newPassenger = () => ({ key: ++passengerKey, name: '', demo_id: '', ticket_type: 'adult', birth_date: '', entitlement_confirmed: false })
const form = reactive({ seat_class: '', insurance: false, passengers: [newPassenger()] })
const idRule = { pattern: /^DEMO[0-9]{6}$/, message: '请输入 DEMO 加六位数字', trigger: 'blur' }
const nameRule = { required: true, whitespace: true, min: 2, message: '请输入至少两个字符的姓名', trigger: 'blur' }
let timer
let request

const selected = computed(() => draft.value?.seats.find((seat) => seat.seat_class === form.seat_class))
const travelDate = computed(() => railwayDate(draft.value?.trip.departure_at))
const paidSeats = computed(() => form.passengers.filter((person) => person.ticket_type !== 'free_child').length)
const hasChildren = computed(() => form.passengers.some((person) => isChild(person.ticket_type)))
const isChild = (type) => type === 'child' || type === 'free_child'
// 费用预览使用服务端返回的规则，订单实际金额以提交响应为准。
const breakdown = computed(() => {
  const rules = draft.value?.pricing
  if (!rules || !selected.value) return { fares: [], ticket: 0, insurance: 0, total: 0 }
  const fares = form.passengers.map((person) => Math.floor((selected.value.fare_fen * rules.ticket_rates[person.ticket_type] + 50) / 100))
  const ticket = fares.reduce((sum, fare) => sum + fare, 0)
  const insurance = form.insurance ? rules.insurance_fen_per_person * paidSeats.value : 0
  return { fares, ticket, insurance, total: ticket + insurance }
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
  const serverTime = Date.parse(data.server_time)
  const expiresAt = Date.parse(data.expires_at)
  function update() {
    const now = serverTime + (performance.now() - atLoad)
    remaining.value = Math.max(0, Math.ceil((expiresAt - now) / 1000))
    pastTravelDate.value = travelDate.value < railwayDate(now)
    if (pastTravelDate.value || !remaining.value) clearInterval(timer)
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
  pastTravelDate.value = false
  draft.value = null
  Object.assign(form, { seat_class: '', insurance: false, passengers: [newPassenger()] })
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
  if (form.passengers.length < 5) form.passengers.push(newPassenger())
}

function demoBirthDate(type) {
  const years = type === 'free_child' ? 3 : type === 'child' ? 9 : 22
  return `${Number(travelDate.value.slice(0, 4)) - years}-01-01`
}

function fillDemo() {
  const names = ['林小舟', '周远行', '李星河', '许明月', '陈南山']
  form.passengers.forEach((passenger, index) => {
    passenger.name = names[index]
    passenger.demo_id = `DEMO${String(index + 1).padStart(6, '0')}`
    passenger.birth_date = demoBirthDate(passenger.ticket_type)
  })
  formRef.value.clearValidate()
}

async function submit(payNow) {
  if (busy.value || pastTravelDate.value || !remaining.value) return
  if (!selected.value || selected.value.remaining < paidSeats.value) {
    failure.value = '该席别余票不足，请选择其他席别或减少人数'
    return
  }
  busy.value = true
  failure.value = ''
  const active = draft.value
  try {
    if (!(await formRef.value.validate().catch(() => false))) return
    const order = await api(`/booking-drafts/${active.id}/submit`, { method: 'POST', body: {
      seat_class: form.seat_class, insurance: form.insurance, pay_now: payNow,
      passengers: form.passengers.map(({ key, birth_date, ...person }) => ({ ...person, birth_date: birth_date || null })),
    } })
    if (draft.value === active) {
      active.order = order
      clearInterval(timer)
      await router.push({ name: order.paid_at ? 'orders' : 'pending-orders' })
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
        <div><h1>{{ draft.order ? (draft.order.paid_at ? '模拟订单已支付' : '等待支付') : '填写订单' }}</h1><p>{{ draft.trip.source_label }} · 演示班次</p></div>
        <div v-if="!draft.order" class="timer" :class="{ 'timer-expired': !remaining }">
          <span>{{ pastTravelDate ? '乘车日期已过' : remaining ? '提交剩余时间' : '草稿已超时' }}</span>
          <strong v-if="!pastTravelDate">{{ countdown }}</strong>
        </div>
      </div>
      <div class="panel booking-trip">
        <div class="train-code"><strong>{{ draft.trip.code }}</strong><span>{{ shortDate(draft.trip.departure_at) }}</span></div>
        <TripTimes :trip="draft.trip" />
      </div>
      <div v-if="draft.order" class="panel receipt" role="status">
        <h2>订单详情</h2><p class="order-number">订单号 {{ draft.order.id }}</p>
        <ul><li v-for="(person, index) in draft.order.passengers" :key="index">{{ person.name }} · {{ ticketLabel(person.ticket_type) }} · 编号尾号 {{ person.demo_id_tail }}</li></ul>
        <p class="receipt-price">订单合计 <strong>{{ money(draft.order.total_fen) }}</strong></p>
        <div class="receipt-actions">
          <RouterLink v-if="draft.order.paid_at" class="primary-link" :to="{ name: 'order', params: { orderId: draft.order.id } }">查看订单详情</RouterLink>
          <RouterLink v-else class="primary-link" :to="{ name: 'pending-orders' }">前往等待支付</RouterLink>
          <RouterLink class="action-link" :to="{ name: 'trains', query: returnQuery }">继续查询车票</RouterLink>
        </div>
      </div>
      <div v-else class="booking-layout">
        <ElForm ref="formRef" class="panel passenger-panel" :model="form" label-position="top" @submit.prevent="submit(true)">
          <div class="section-heading"><h2>乘客与席别</h2><button class="text-button accent-link" type="button" :disabled="busy" @click="fillDemo">填入虚构乘客</button></div>
          <ElFormItem label="席别">
            <ElSelect v-model="form.seat_class" :disabled="busy" aria-label="席别">
              <ElOption v-for="seat in draft.seats" :key="seat.seat_class" :value="seat.seat_class" :disabled="!seat.remaining"
                        :label="`${seat.label} · ${seat.remaining ? `余 ${seat.remaining} 张` : '售罄'}`" />
            </ElSelect>
          </ElFormItem>
          <div v-for="(person, index) in form.passengers" :key="person.key" class="fare-passenger">
            <div class="section-heading">
              <strong>乘客 {{ index + 1 }}</strong>
              <button v-if="form.passengers.length > 1" type="button" class="text-button remove-passenger" :disabled="busy"
                      :aria-label="`移除乘客 ${index + 1}`" @click="form.passengers.splice(index, 1)">移除</button>
            </div>
            <div class="fare-passenger-fields">
              <ElFormItem label="姓名" :prop="`passengers.${index}.name`" :rules="nameRule">
                <ElInput v-model="person.name" maxlength="40" :disabled="busy" placeholder="虚构姓名" />
              </ElFormItem>
              <ElFormItem label="演示编号" :prop="`passengers.${index}.demo_id`" :rules="[{ required: true, message: '请输入演示编号' }, idRule]">
                <ElInput v-model="person.demo_id" maxlength="10" :disabled="busy" placeholder="DEMO000001" />
              </ElFormItem>
              <ElFormItem label="票种">
                <select v-model="person.ticket_type" :aria-label="`乘客 ${index + 1} 票种`" :disabled="busy" class="fare-select"
                        @change="person.entitlement_confirmed = false">
                  <option v-for="(label, key) in ticketTypes" :key="key" :value="key">{{ label }}</option>
                </select>
              </ElFormItem>
              <ElFormItem v-if="hasChildren || person.birth_date" label="出生日期" :required="isChild(person.ticket_type)">
                <ElInput v-model="person.birth_date" type="date" :max="travelDate" :disabled="busy"
                         :aria-label="`乘客 ${index + 1} 出生日期`" />
              </ElFormItem>
            </div>
            <p v-if="person.ticket_type === 'free_child'" class="fare-note">未满 6 周岁且不单独占座，已随订单申报。</p>
            <ElCheckbox v-if="['student', 'military'].includes(person.ticket_type)" v-model="person.entitlement_confirmed" :disabled="busy">
              {{ person.ticket_type === 'student' ? '确认符合学生乘车区间、核验及次数要求' : '确认持有符合优待票规定的证件' }}
            </ElCheckbox>
          </div>
          <button class="text-button accent-link" type="button" :disabled="busy || form.passengers.length >= 5" @click="addPassenger">＋ 添加乘客</button>
          <div class="insurance-field"><ElCheckbox v-model="form.insurance" :disabled="busy">添加演示保险（{{ money(draft.pricing.insurance_fen_per_person) }}/占座旅客）</ElCheckbox></div>
          <p v-if="hasChildren" class="fare-note">按乘车日计算年龄。儿童须与持票成年人同行，请同时填写同行成人的出生日期。</p>
          <ElAlert v-if="failure" class="form-alert" :title="failure" type="warning" :closable="false" show-icon />
          <ElAlert v-if="pastTravelDate" class="form-alert" title="乘车日期已过，请返回查询页选择今天或之后的班次。" type="warning" :closable="false" />
          <ElAlert v-else-if="!remaining && !failure" class="form-alert" title="订单草稿已超时，请返回查询页重新预订。" type="warning" :closable="false" />
          <div class="booking-actions">
            <ElButton size="large" type="primary" native-type="submit" :disabled="pastTravelDate || !remaining || !selected?.remaining" :loading="busy">
              确认模拟订单并支付
            </ElButton>
            <ElButton size="large" :disabled="busy || pastTravelDate || !remaining || !selected?.remaining" @click="submit(false)">稍后支付</ElButton>
          </div>
          <p class="fare-note payment-note">稍后支付会保存订单，余票以支付时为准。</p>
        </ElForm>
        <aside class="panel price-panel" aria-label="费用明细">
          <h2>费用明细</h2>
          <dl>
            <div v-for="(person, index) in form.passengers" :key="person.key">
              <dt>{{ person.name || `乘客 ${index + 1}` }} · {{ ticketLabel(person.ticket_type) }}</dt>
              <dd>{{ money(breakdown.fares[index] || 0) }}</dd>
            </div>
            <div><dt>车票小计 · {{ paidSeats }} 个席位</dt><dd>{{ money(breakdown.ticket) }}</dd></div>
            <div><dt>保险</dt><dd>{{ money(breakdown.insurance) }}</dd></div>
            <div class="price-total"><dt>合计</dt><dd>{{ money(breakdown.total) }}</dd></div>
          </dl>
          <details class="fare-policy">
            <summary>票种与适用条件</summary>
            <p>学生票按模拟全价的 75% 计算，实际购票须核验资质、区间及学年内剩余次数。</p>
            <p>持残疾军人证、伤残人民警察证或国家综合性消防救援队伍残疾人员证的旅客可购买优待票。持证优待票和儿童优惠票在本系统按模拟全价的 50% 计算。</p>
            <p>每名持票成年人可申报一名未满 6 周岁、不占座的儿童。未满 6 周岁且需占座、超出免票名额或年满 6 周岁未满 14 周岁时，须购买儿童优惠票。</p>
            <p>资格确认与票价仅用于实训。<a href="https://kyfw.12306.cn/otn/gonggao/saleTicketMeans.html" target="_blank" rel="noopener">查看 12306 规程 ↗</a></p>
          </details>
        </aside>
      </div>
    </template>
  </section>
</template>
