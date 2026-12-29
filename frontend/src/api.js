// 封装同源 API 请求、错误消息和业务会话失效事件。
function errorMessage(detail) {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail[0]?.msg?.replace(/^Value error, /, '') || '请检查输入内容'
  return '请求失败，请稍后重试'
}

export async function api(path, options = {}) {
  const { body, signal, ...request } = options
  let response
  try {
    response = await fetch(`/api/v1${path}`, {
      ...request,
      credentials: 'same-origin',
      headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(15000)]) : AbortSignal.timeout(15000),
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new Error('无法连接购票服务，请检查后端是否已启动')
  }
  if (response.status === 204) return null
  const data = await response.json().catch(() => null)
  if (!response.ok || data === null) {
    // 业务请求失效才全局回跳，登录失败和首次恢复由调用方处理。
    if (response.status === 401 && !path.startsWith('/auth/')) {
      window.dispatchEvent(new Event('railway-session-expired'))
    }
    const error = new Error(errorMessage(data?.detail))
    error.status = response.status
    throw error
  }
  return data
}
