// 管理当前用户，刷新后由服务器根据 HttpOnly Cookie 恢复会话。
import { ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '@/api'

export const useAuth = defineStore('auth', () => {
  const user = ref(null)
  let restored = false
  let pending

  // 多次导航共享同一次恢复请求，连接错误可在下一次导航重试。
  async function restore() {
    if (restored) return
    if (!pending) {
      pending = api('/auth/me').then((value) => {
        user.value = value
        restored = true
      }).catch((error) => {
        user.value = null
        restored = error.status === 401
      }).finally(() => {
        pending = undefined
      })
    }
    await pending
  }

  async function login(body) {
    user.value = await api('/auth/login', { method: 'POST', body })
    restored = true
  }

  function register(body) {
    return api('/auth/register', { method: 'POST', body })
  }

  async function logout() {
    await api('/auth/logout', { method: 'POST' })
    clear()
  }

  async function updateProfile(displayName) {
    const currentUser = user.value
    const profile = await api('/profile', { method: 'PATCH', body: { display_name: displayName } })
    if (user.value === currentUser) user.value = profile
  }

  function clear() {
    user.value = null
    restored = true
  }

  return { user, restore, login, register, logout, updateProfile, clear }
})
