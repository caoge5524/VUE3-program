<script setup>
// 应用外壳统一提供导航、当前用户和退出登录入口。
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElConfigProvider } from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { useAuth } from './stores/auth'
import TrainSplash from './components/TrainSplash.vue'

const auth = useAuth()
const router = useRouter()
const notice = ref('')
const leaving = ref(false)
const starting = ref(true)
const showTrain = ref(false)
const transitionKey = ref(0)
const content = ref()
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')

onMounted(async () => {
  try {
    await router.isReady()
    if (router.currentRoute.value.name === 'login' && !reducedMotion.matches) {
      showTrain.value = true
      await new Promise((resolve) => window.setTimeout(resolve, 920))
    }
  } finally {
    starting.value = false
  }
})

watch(() => router.currentRoute.value.path, () => {
  if (!starting.value) transitionKey.value++
})

function focusContent() {
  if (!content.value?.contains(document.activeElement)) content.value?.focus({ preventScroll: true })
}

async function logout() {
  leaving.value = true
  notice.value = ''
  try {
    await auth.logout()
    await router.replace({ name: 'login' })
  } catch (error) {
    notice.value = error.message
  } finally {
    leaving.value = false
  }
}
</script>

<template>
  <ElConfigProvider :locale="zhCn">
    <Transition name="splash">
      <TrainSplash v-if="starting && showTrain" />
    </Transition>
    <template v-if="!starting">
      <a class="skip-link" href="#content">跳到内容</a>
      <header class="site-header">
        <div class="site-width header-inner">
          <RouterLink class="brand" :to="{ name: auth.user ? 'trains' : 'login' }" aria-label="铁路购票首页">
            <span class="brand-mark" aria-hidden="true"><i></i><i></i><i></i></span>
            <span><strong>铁路购票</strong><span class="brand-number">12306 实训</span></span>
          </RouterLink>
          <nav v-if="auth.user" class="site-nav" aria-label="站点导航">
            <div class="nav-pages">
              <RouterLink :to="{ name: 'trains' }" :class="{ 'nav-current': $route.name === 'booking' }">车票查询</RouterLink>
              <RouterLink :to="{ name: 'orders' }" :class="{ 'nav-current': $route.name === 'order' }">我的订单</RouterLink>
              <RouterLink :to="{ name: 'rail-map' }">铁路地图</RouterLink>
              <RouterLink :to="{ name: 'profile' }">个人信息</RouterLink>
            </div>
            <button class="text-button nav-logout" type="button" :disabled="leaving" @click="logout">退出</button>
          </nav>
          <span v-else class="header-caption">铁路客运服务演示</span>
        </div>
      </header>
      <p v-if="notice" class="site-width global-error" role="alert">{{ notice }}</p>
      <main id="content" ref="content" tabindex="-1" class="site-main">
        <RouterView v-slot="{ Component, route }">
          <Transition name="rail-route" mode="out-in" @after-enter="focusContent">
            <div :key="route.path"><component :is="Component" /></div>
          </Transition>
        </RouterView>
      </main>
      <footer class="site-footer">
        <div class="site-width footer-inner">
          <span>铁路购票 · 课程实训</span>
          <span>历史时刻表 / 模拟票价与库存</span>
        </div>
      </footer>
      <div v-if="transitionKey" :key="transitionKey" class="route-curtain" aria-hidden="true"></div>
    </template>
  </ElConfigProvider>
</template>
