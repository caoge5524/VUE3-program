<script setup>
// 可复用的出发站与到达站联想组件，向父组件返回所选车站对象。
import { computed, onBeforeUnmount, ref } from 'vue'
import { ElOption, ElSelect } from 'element-plus'
import { api } from '@/api'

const model = defineModel({ type: Object, default: null })
defineProps({ label: { type: String, required: true } })
const stations = ref([])
const busy = ref(false)
const failed = ref(false)
let request

const options = computed(() => {
  // 保留当前所选车站，搜索结果变化后仍显示原站名。
  const current = model.value
  return current && !stations.value.some((item) => item.id === current.id)
    ? [current, ...stations.value] : stations.value
})

async function search(keyword) {
  request?.abort()
  const active = new AbortController()
  request = active
  busy.value = true
  failed.value = false
  try {
    const result = await api(`/stations?${new URLSearchParams({ keyword })}`, { signal: active.signal })
    if (request === active) stations.value = result
  } catch (error) {
    if (request === active && error.name !== 'AbortError') {
      failed.value = true
      stations.value = []
    }
  } finally {
    if (request === active) busy.value = false
  }
}

function pick(id) {
  model.value = options.value.find((item) => item.id === id) || null
}

onBeforeUnmount(() => request?.abort())
</script>

<template>
  <ElSelect :model-value="model?.id" :aria-label="label" :loading="busy" placeholder="站名 / 拼音"
            :no-match-text="failed ? '连接失败，请重试' : '没有匹配的车站'"
            :no-data-text="failed ? '连接失败，请重试' : '没有匹配的车站'"
            clearable filterable remote :remote-method="search" @update:model-value="pick"
            @visible-change="(open) => { if (open) search('') }">
    <ElOption v-for="station in options" :key="station.id" :label="station.name" :value="station.id">
      <span>{{ station.name }}</span><span class="station-code">{{ station.code }}</span>
    </ElOption>
  </ElSelect>
</template>
