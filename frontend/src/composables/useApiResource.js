import { ref, shallowRef, watch } from 'vue'
import { api } from '@/api'

export function useApiResource(path) {
  const data = shallowRef(null)
  const failure = ref('')
  const loading = ref(true)
  const revision = ref(0)

  watch([path, revision], async ([url], _, onCleanup) => {
    const request = new AbortController()
    onCleanup(() => request.abort())
    data.value = null
    failure.value = ''
    loading.value = Boolean(url)
    if (!url) return
    try {
      const response = await api(url, { signal: request.signal })
      if (!request.signal.aborted) data.value = response
    } catch (error) {
      if (!request.signal.aborted) failure.value = error.message
    } finally {
      if (!request.signal.aborted) loading.value = false
    }
  }, { immediate: true })

  return { data, failure, loading, reload: () => revision.value++ }
}
