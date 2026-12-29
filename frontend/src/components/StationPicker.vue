<script setup>
import { computed, ref } from 'vue'
import { ElSelectV2 } from 'element-plus'

const model = defineModel({ type: Object, default: null })
const props = defineProps({
  label: { type: String, required: true },
  directory: { type: Object, default: null },
  loading: Boolean,
  failure: { type: String, default: '' },
})
const keyword = ref('')
const cityKey = (name) => `city:${name}`
const stationKey = (id) => `station:${id}`
const current = computed(() => !model.value ? null : model.value.city ? cityKey(model.value.city) : stationKey(model.value.id))
const cityOptions = computed(() => (props.directory?.cities || []).map((city) => ({
  label: city.name, value: cityKey(city.name), city: city.name, pinyin: city.pinyin, initials: city.initials,
})))
const stationOptions = computed(() => (props.directory?.stations || []).map((station) => ({
  label: station.name, value: stationKey(station.id), ...station, city: undefined, stationCity: station.city,
})))

const optionsByKey = computed(() => new Map([...cityOptions.value, ...stationOptions.value].map((option) => [option.value, option])))

const options = computed(() => {
  const query = keyword.value.trim().toLowerCase()
  if (query) {
    const matches = (option) => option.label.includes(query) || (option.city && `${option.label}市` === query) || option.pinyin?.startsWith(query)
      || option.initials?.startsWith(query) || option.code?.toLowerCase().startsWith(query)
    const cities = cityOptions.value.filter(matches)
    const stations = stationOptions.value.filter(matches)
    return [
      ...(cities.length ? [{ label: '铁路城市 · 含市内各站', value: 'group:cities', options: cities }] : []),
      ...(stations.length ? [{ label: '具体车站', value: 'group:stations', options: stations }] : []),
    ]
  }
  const groups = new Map()
  for (const city of cityOptions.value) {
    const letter = city.pinyin[0]?.toUpperCase() || '#'
    if (!groups.has(letter)) groups.set(letter, [])
    groups.get(letter).push(city)
  }
  const grouped = Array.from(groups, ([label, options]) => ({ label, value: `group:${label}`, options }))
  if (!grouped.length && stationOptions.value.length) grouped.push({ label: '具体车站', value: 'group:stations', options: stationOptions.value })
  if (model.value?.id) {
    const existing = optionsByKey.value.get(current.value)
    if (grouped[0]?.value !== 'group:stations' || !existing) {
      grouped.unshift({ label: '已选车站', value: 'group:selected', options: [existing || { label: model.value.name, value: current.value }] })
    }
  }
  return grouped
})

function pick(key) {
  const option = optionsByKey.value.get(key)
  if (option?.city) model.value = { city: option.city, name: option.label }
  else if (option) model.value = { id: option.id, name: option.label }
  else if (key !== current.value) model.value = null
}
</script>

<template>
  <ElSelectV2 :model-value="current" :options="options" :aria-label="label" :loading="loading" :height="350"
              :no-data-text="failure || '没有可选铁路城市'" :no-match-text="failure || '没有匹配的城市或车站'"
              :placeholder="model?.name || '城市 / 车站 / 拼音'" filterable clearable default-first-option
              :filter-method="(value) => keyword = value" @update:model-value="pick"
              @visible-change="(open) => { if (!open) keyword = '' }">
    <template #default="{ item }">
      <span>{{ item.label }}</span>
      <span v-if="item.code" class="station-code">{{ item.code }}</span>
    </template>
  </ElSelectV2>
</template>
