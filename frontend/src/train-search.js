export const categories = [['G', 'G 高铁'], ['D', 'D 动车'], ['C', 'C 城际']]

const endpointFields = ['origin', 'destination']

export function endpointFromQuery(query, field) {
  const city = query[`${field}_city`]
  if (typeof city === 'string' && city) return { city, name: city }
  const rawId = query[field]
  const id = typeof rawId === 'string' ? Number(rawId) : 0
  if (!Number.isSafeInteger(id) || id < 1) return null
  const name = query[`${field}_name`]
  return { id, name: typeof name === 'string' && name ? name : `车站 ${id}` }
}

export function trainQuery(form) {
  const query = { date: form.date, sort: form.sort }
  for (const field of endpointFields) {
    const point = form[field]
    if (point.city) query[`${field}_city`] = point.city
    else Object.assign(query, { [field]: String(point.id), [`${field}_name`]: point.name })
  }
  if (form.category) query.category = form.category
  if (form.seat) query.seat_class = form.seat
  if (form.available) query.available = 'true'
  return query
}

export function trainRequestParams(form, page) {
  const params = new URLSearchParams(trainQuery(form))
  for (const field of endpointFields) params.delete(`${field}_name`)
  params.set('page', Math.min(page, 1000))
  return params
}
