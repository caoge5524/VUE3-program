<script setup>
// 应用外壳统一提供导航、当前用户和退出登录入口。
import { onMounted, provide, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElConfigProvider } from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { useAuth } from './stores/auth'
import TrainSplash from './components/TrainSplash.vue'
import firstTrain from './assets/route-train-1.jpg'
import secondTrain from './assets/route-train-2.jpg'

const auth = useAuth()
const router = useRouter()
const notice = ref('')
const leaving = ref(false)
const starting = ref(true)
const showTrain = ref(false)
const content = ref()
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
const routeImages = [firstTrain, secondTrain]
const routeTransition = ref(0)
const routeImageIndex = ref(-1)
const routeCurtainVisible = ref(false)
const appearanceKey = 'railway.appearance'
const routeEffectsKey = 'railway.route-effects'

function storedPreference(key) {
  try { return window.localStorage.getItem(key) } catch { return null }
}

function savePreference(key, value) {
  try { window.localStorage.setItem(key, value) } catch { /* 当前会话仍可切换设置。 */ }
}

const darkAppearance = ref(storedPreference(appearanceKey) === 'dark')
const classicTransition = ref(storedPreference(routeEffectsKey) === 'off')
provide('darkAppearance', darkAppearance)

watch(darkAppearance, (dark) => {
  document.documentElement.classList.toggle('dark', dark)
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#101c1b' : '#103231')
  savePreference(appearanceKey, dark ? 'dark' : 'light')
}, { immediate: true })

watch(classicTransition, (classic) => {
  routeCurtainVisible.value = false
  if (!classic && !reducedMotion.matches) {
    for (const src of routeImages) new Image().src = src
  }
  savePreference(routeEffectsKey, classic ? 'off' : 'on')
}, { immediate: true })

onMounted(async () => {
  try {
    await router.isReady()
    if (router.currentRoute.value.name === 'login' && !reducedMotion.matches) {
      showTrain.value = true
      await new Promise((resolve) => window.setTimeout(resolve, 1400))
    }
  } finally {
    starting.value = false
  }
})

function showRouteCurtain() {
  if (reducedMotion.matches) return
  if (!classicTransition.value) routeImageIndex.value = (routeImageIndex.value + 1) % routeImages.length
  routeTransition.value++
  routeCurtainVisible.value = true
}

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
          <div class="site-preferences" role="group" aria-label="显示设置">
            <button class="preference-button" type="button" :aria-pressed="classicTransition" @click="classicTransition = !classicTransition">
              去除页面切换图片
            </button>
            <button class="preference-button" type="button" aria-label="整体外观（深色模式）" :aria-pressed="darkAppearance" @click="darkAppearance = !darkAppearance">
              整体外观 <span aria-hidden="true">{{ darkAppearance ? '深色' : '浅色' }}</span>
            </button>
          </div>
          <nav v-if="auth.user" class="site-nav" aria-label="站点导航">
            <div class="nav-pages">
              <RouterLink :to="{ name: 'trains' }" :class="{ 'nav-current': $route.name === 'booking' }">车票查询</RouterLink>
              <RouterLink :to="{ name: 'pending-orders' }">等待支付</RouterLink>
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
      <main id="content" ref="content" tabindex="-1" class="site-main"
            :class="{ 'site-main-scenic': $route.name !== 'login' && $route.name !== 'rail-map' }">
        <RouterView v-slot="{ Component, route }">
          <Transition :name="classicTransition ? 'rail-route-classic' : 'rail-route'" mode="out-in"
                      @before-leave="showRouteCurtain" @enter="focusContent">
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
      <div v-if="routeCurtainVisible" :key="routeTransition" class="route-curtain"
           :class="{ 'route-curtain-classic': classicTransition }" aria-hidden="true"
           @animationend.self="routeCurtainVisible = false">
        <img v-if="!classicTransition" :src="routeImages[routeImageIndex]" alt="">
      </div>
    </template>
  </ElConfigProvider>
</template>
