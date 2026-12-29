<script setup>
// 应用外壳统一提供导航、当前用户和退出登录入口。
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElConfigProvider } from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { useAuth } from './stores/auth'

const auth = useAuth()
const router = useRouter()
const notice = ref('')
const leaving = ref(false)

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
    <a class="skip-link" href="#content">跳到内容</a>
    <header class="site-header">
      <div class="site-width header-inner">
        <RouterLink class="brand" :to="{ name: auth.user ? 'trains' : 'login' }" aria-label="铁路购票首页">
          <span class="brand-mark" aria-hidden="true"><i></i><i></i><i></i></span>
          <span><strong>铁路购票</strong><span class="brand-number">12306 实训</span></span>
        </RouterLink>
        <nav v-if="auth.user" class="site-nav" aria-label="站点导航">
          <RouterLink :to="{ name: 'trains' }">车票查询</RouterLink>
          <span class="session-name">{{ auth.user.display_name }}</span>
          <button class="text-button" type="button" :disabled="leaving" @click="logout">退出</button>
        </nav>
        <span v-else class="header-caption">铁路客运服务演示</span>
      </div>
    </header>
    <p v-if="notice" class="site-width global-error" role="alert">{{ notice }}</p>
    <main id="content" tabindex="-1" class="site-main"><RouterView /></main>
    <footer class="site-footer">
      <div class="site-width footer-inner">
        <span>铁路购票 · 课程实训</span>
        <span>历史时刻表 / 模拟票价与库存</span>
      </div>
    </footer>
  </ElConfigProvider>
</template>
