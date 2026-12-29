<script setup>
import { computed } from 'vue'
import { clock, dayDelta } from '@/format'

const props = defineProps({ trip: { type: Object, required: true }, elapsed: { type: String, default: '' } })
const days = computed(() => dayDelta(props.trip.departure_at, props.trip.arrival_at))
</script>

<template>
  <div class="train-times">
    <div><strong>{{ clock(trip.departure_at) }}</strong><span>{{ trip.origin }}</span></div>
    <div class="duration">
      <span v-if="elapsed">{{ elapsed }}</span>
      <i aria-hidden="true"></i>
    </div>
    <div>
      <strong>{{ clock(trip.arrival_at) }}<sup v-if="days">+{{ days }}</sup></strong>
      <span>{{ trip.destination }}</span>
    </div>
  </div>
</template>
