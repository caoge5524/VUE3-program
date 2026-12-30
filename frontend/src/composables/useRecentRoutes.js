import { ref } from 'vue'

const MAX_RECENT_ROUTES = 5

function validEndpoint(point) {
  return point && typeof point.name === 'string' && point.name.trim()
    && (typeof point.city === 'string' && point.city.trim() || Number.isSafeInteger(point.id) && point.id > 0)
}

function endpointKey(point) {
  return point.city ? ['city', point.city] : ['station', point.id]
}

export function routeKey({ origin, destination }) {
  return JSON.stringify([endpointKey(origin), endpointKey(destination)])
}

function readRoutes(key) {
  try {
    const stored = JSON.parse(localStorage.getItem(key))
    return Array.isArray(stored)
      ? stored.filter((route) => validEndpoint(route?.origin) && validEndpoint(route?.destination)).slice(0, MAX_RECENT_ROUTES)
      : []
  } catch {
    return []
  }
}

export function useRecentRoutes(username) {
  const key = `railway.recent-routes.${username}`
  const routes = ref(readRoutes(key))

  function save(entries) {
    routes.value = entries
    try {
      localStorage.setItem(key, JSON.stringify(entries))
    } catch { /* 存储不可用时，仍可在当前页面复用路线。 */ }
  }

  function remember(origin, destination) {
    const entry = { origin, destination }
    const identity = routeKey(entry)
    save([entry, ...routes.value.filter((route) => routeKey(route) !== identity)].slice(0, MAX_RECENT_ROUTES))
  }

  return { routes, remember, clear: () => save([]) }
}
