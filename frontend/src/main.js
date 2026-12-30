// 应用启动与会话失效后的全局路由处理。
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import 'element-plus/dist/index.css'
import 'element-plus/theme-chalk/dark/css-vars.css'
import './style.css'

import App from './App.vue'
import router from './router'
import { useAuth } from './stores/auth'

const app = createApp(App)

app.use(createPinia())
app.use(router)

window.addEventListener('railway-session-expired', () => {
  useAuth().clear()
  const route = router.currentRoute.value
  if (route.meta.auth) router.replace({ name: 'login', query: { redirect: route.fullPath } })
})

app.mount('#app')
