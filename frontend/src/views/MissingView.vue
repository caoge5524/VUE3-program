<script setup>
import { useAuth } from '@/stores/auth'

const auth = useAuth()
</script>

<template>
  <section class="site-width missing-page" aria-labelledby="missing-title">
    <div class="panel missing-panel">
      <p class="missing-code">404</p>
      <h1 id="missing-title">页面未找到</h1>
      <p class="missing-description">这个链接可能已失效，也可以检查地址后再试。</p>
      <RouterLink class="primary-link" :to="{ name: auth.user ? 'trains' : 'login' }">
        {{ auth.user ? '返回车票查询' : '返回登录页' }} <span aria-hidden="true">→</span>
      </RouterLink>
    </div>
  </section>
</template>
