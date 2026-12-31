// 页面入口、登录守卫及受保护路径回跳。
import { createRouter, createWebHistory } from 'vue-router'
import { useAuth } from '@/stores/auth'

function ordersPage(route) {
  const page = typeof route.query.page === 'string' ? Number(route.query.page) : 1
  return Number.isSafeInteger(page) && page > 0 ? page : 1
}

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
    { path: '/orders', name: 'orders', component: () => import('@/views/OrdersView.vue'),
      props: (route) => ({ page: ordersPage(route) }), meta: { auth: true } },
    { path: '/pending-orders', name: 'pending-orders', component: () => import('@/views/OrdersView.vue'),
      props: (route) => ({ page: ordersPage(route), pending: true }), meta: { auth: true } },
    { path: '/orders/:orderId', name: 'order', component: () => import('@/views/OrderView.vue'),
      props: (route) => ({ orderId: route.params.orderId, page: ordersPage(route) }), meta: { auth: true } },
    { path: '/rail-map', name: 'rail-map', component: () => import('@/views/RailMapView.vue'), meta: { auth: true } },
    { path: '/profile', name: 'profile', component: () => import('@/views/ProfileView.vue'), meta: { auth: true } },
    { path: '/:pathMatch(.*)*', name: 'missing', component: () => import('@/views/MissingView.vue') },
  ],
  scrollBehavior(to, from) {
    return to.path !== from.path || (['orders', 'pending-orders'].includes(to.name) && to.query.page !== from.query.page)
      ? { top: 0 } : false
  },
})

router.beforeEach(async (to) => {
  const session = useAuth()
  await session.restore()
  if (to.meta.auth && !session.user) return { name: 'login', query: { redirect: to.fullPath } }
  if (to.name === 'login' && session.user) return destination(router, to.query.redirect)
})

export default router
