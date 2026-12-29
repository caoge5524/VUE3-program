<script setup>
// 登录页面负责表单校验，并在会话建立后恢复用户原本的目标路由。
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElAlert, ElButton, ElForm, ElFormItem, ElInput } from 'element-plus'
import { destination } from '@/router'
import { useAuth } from '@/stores/auth'

const form = reactive({ username: '', password: '' })
const formRef = ref()
const busy = ref(false)
const failure = ref('')
const auth = useAuth()
const router = useRouter()
const route = useRoute()
const rules = {
  username: [{ required: true, whitespace: true, message: '请输入账号', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

function useDemo() {
  Object.assign(form, { username: 'rail_demo', password: 'RailDemo2026!' })
  formRef.value.clearValidate()
  failure.value = ''
}

async function submit() {
  if (busy.value || !(await formRef.value.validate().catch(() => false))) return
  try {
    busy.value = true
    failure.value = ''
    await auth.login({ username: form.username.trim(), password: form.password })
    await router.replace(destination(router, route.query.redirect))
  } catch (error) {
    failure.value = error.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="site-width login-layout">
    <div class="login-intro">
      <div class="login-scene" aria-hidden="true"></div>
      <div class="login-story">
        <p class="intro-kicker"><span aria-hidden="true"></span> 铁路客运实训</p>
        <h1>下一站，<br>即刻出发。</h1>
        <p class="intro-text">从查询时刻、选择席位，到确认车票，<br class="story-break">体验一次完整的铁路购票。</p>
      </div>
      <div class="sample-board" aria-label="历史班次示例">
        <div class="sample-top"><span>班次示例</span><strong>C1001</strong></div>
        <div class="sample-stops">
          <div><strong>长春</strong><span>始发</span></div>
          <span class="sample-track" aria-hidden="true"></span>
          <div><strong>吉林</strong><span>经停</span></div>
          <span class="sample-track" aria-hidden="true"></span>
          <div><strong>延吉西</strong><span>终到</span></div>
        </div>
      </div>
    </div>
    <div class="login-card">
      <div class="login-card-title">
        <h2>欢迎登录</h2>
        <p>使用实训账号查询车票、管理订单。</p>
      </div>
      <ElForm ref="formRef" :model="form" :rules="rules" label-position="top" size="large" @submit.prevent="submit">
        <ElFormItem label="账号" prop="username">
          <ElInput v-model="form.username" autocomplete="username" maxlength="40" placeholder="请输入账号" />
        </ElFormItem>
        <ElFormItem label="密码" prop="password">
          <ElInput v-model="form.password" type="password" autocomplete="current-password" maxlength="128"
                   placeholder="请输入密码" show-password />
        </ElFormItem>
        <ElAlert v-if="failure" class="form-alert" :title="failure" type="error" :closable="false" show-icon />
        <ElButton class="full-button" type="primary" native-type="submit" :loading="busy">登录 <span aria-hidden="true">→</span></ElButton>
      </ElForm>
      <div class="login-demo">
        <span>体验模拟购票</span>
        <button class="text-button accent-link" type="button" :disabled="busy" @click="useDemo">填入演示账号</button>
      </div>
    </div>
  </section>
</template>
