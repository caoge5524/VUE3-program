// 页面入口、登录守卫及受保护路径回跳。
import { createRouter, createWebHistory } from 'vue-router'
import { useAuth } from '@/stores/auth'

export function destination(router, redirect) {
  // 回跳目标须为站内受保护路由，直接访问首页时进入查票页。
  if (typeof redirect === 'string' && redirect.startsWith('/') && !redirect.startsWith('//')) {
    const target = router.resolve(redirect)
    if (target.meta.auth) return { name: target.name, params: target.params, query: target.query, hash: target.hash }
  }
  return { name: 'trains' }
}

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', name: 'login', component: () => import('@/views/LoginView.vue') },
    { path: '/trains', name: 'trains', component: () => import('@/views/TrainsView.vue'), meta: { auth: true } },
    { path: '/booking/:draftId', name: 'booking', component: () => import('@/views/BookingView.vue'), meta: { auth: true } },
    { path: '/:pathMatch(.*)*', name: 'missing', component: () => import('@/views/MissingView.vue') },
  ],
  scrollBehavior(to, from) {
    return to.path === from.path ? false : { top: 0 }
  },
})

router.beforeEach(async (to) => {
  const session = useAuth()
  await session.restore()
  if (to.meta.auth && !session.user) return { name: 'login', query: { redirect: to.fullPath } }
  if (to.name === 'login' && session.user) return destination(router, to.query.redirect)
})

export default router
