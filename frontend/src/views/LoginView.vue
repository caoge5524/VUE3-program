<script setup>
// 登录页面负责表单校验，并在会话建立后恢复用户原本的目标路由。
import { computed, nextTick, onBeforeUnmount, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElAlert, ElButton, ElForm, ElFormItem, ElInput } from 'element-plus'
import { destination } from '@/router'
import { useAuth } from '@/stores/auth'
import backgroundVideo from '@/assets/background.mp4'

const form = reactive({ id_number: '', password: '', display_name: '' })
const formRef = ref()
const busy = ref(false)
const failure = ref('')
const notice = ref('')
const registering = ref(false)
const auth = useAuth()
const router = useRouter()
const route = useRoute()
const rules = computed(() => ({
  id_number: [{ required: true, pattern: /^[0-9]{17}[0-9Xx]$/, message: '请输入18位身份证号，末位可为 X', trigger: 'blur' }],
  display_name: [{ required: true, whitespace: true, message: '请输入显示名称', trigger: 'blur' }],
  password: [{ required: true, min: registering.value ? 8 : 1,
    message: registering.value ? '密码至少需要8个字符' : '请输入密码', trigger: 'blur' }],
}))

const videoPreference = 'railway.login-video'
const motionPreference = window.matchMedia('(prefers-reduced-motion: reduce)')
const reduceMotion = ref(motionPreference.matches)
const videoUnavailable = ref(false)
const videoOff = ref(false)
try { videoOff.value = localStorage.getItem(videoPreference) === 'off' } catch { /* 使用默认设置。 */ }
const videoEnabled = computed(() => !videoOff.value && !reduceMotion.value && !videoUnavailable.value)

function updateMotionPreference(event) {
  reduceMotion.value = event.matches
}
motionPreference.addEventListener('change', updateMotionPreference)
onBeforeUnmount(() => motionPreference.removeEventListener('change', updateMotionPreference))

function toggleBackground() {
  videoOff.value = !videoOff.value
  try { localStorage.setItem(videoPreference, videoOff.value ? 'off' : 'on') } catch { /* 当前页面仍可切换。 */ }
}

async function changeMode(register) {
  registering.value = register
  form.password = ''
  failure.value = ''
  notice.value = ''
  await nextTick()
  formRef.value?.clearValidate()
}

function useDemo() {
  Object.assign(form, { id_number: '000000200001010013', password: 'RailDemo2026!' })
  formRef.value.clearValidate()
  failure.value = ''
  notice.value = ''
}

async function submit() {
  if (busy.value || !(await formRef.value.validate().catch(() => false))) return
  try {
    busy.value = true
    failure.value = ''
    const credentials = { id_number: form.id_number, password: form.password }
    if (registering.value) {
      await auth.register({ ...credentials, display_name: form.display_name.trim() })
      await changeMode(false)
      notice.value = '注册成功，请输入密码登录。'
    } else {
      await auth.login(credentials)
      await router.replace(destination(router, route.query.redirect))
    }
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
      <div class="login-scene" aria-hidden="true">
        <video v-if="videoEnabled" :src="backgroundVideo" autoplay muted loop playsinline preload="none"
               @error="videoUnavailable = true"></video>
      </div>
      <div class="login-story">
        <p class="intro-kicker"><span aria-hidden="true"></span> 铁路客运实训</p>
        <h1>下一站，<br>即刻出发。</h1>
        <p class="intro-text">从查询时刻、选择席位，到确认车票，<br class="story-break">体验一次完整的铁路购票。</p>
      </div>
      <div class="sample-board" aria-label="历史班次示例">
        <div class="sample-top"><span>班次示例</span><strong>G1</strong></div>
        <div class="sample-stops">
          <div><strong>北京西</strong><span>始发</span></div>
          <span class="sample-track" aria-hidden="true"></span>
          <div><strong>武汉</strong><span>经停</span></div>
          <span class="sample-track" aria-hidden="true"></span>
          <div><strong>长沙南</strong><span>终到</span></div>
        </div>
      </div>
    </div>
    <div class="login-card">
      <div class="auth-modes" role="group" aria-label="登录或注册">
        <button class="preference-button" type="button" :aria-pressed="!registering" :disabled="busy" @click="changeMode(false)">登录</button>
        <button class="preference-button" type="button" :aria-pressed="registering" :disabled="busy" @click="changeMode(true)">注册</button>
      </div>
      <div class="login-card-title">
        <h2>{{ registering ? '注册实训账号' : '欢迎登录' }}</h2>
        <p>{{ registering ? '用身份证号创建实训账号。' : '使用身份证号登录，查询车票和管理订单。' }}</p>
      </div>
      <ElForm ref="formRef" :model="form" :rules="rules" label-position="top" size="large" @submit.prevent="submit">
        <ElFormItem label="身份证号" prop="id_number">
          <ElInput v-model.trim="form.id_number" autocomplete="username" maxlength="18" placeholder="18位，末位可为 X" />
        </ElFormItem>
        <ElFormItem v-if="registering" label="显示名称" prop="display_name">
          <ElInput v-model.trim="form.display_name" autocomplete="nickname" maxlength="60" placeholder="请输入显示名称" />
        </ElFormItem>
        <ElFormItem label="密码" prop="password">
          <ElInput v-model="form.password" type="password" :autocomplete="registering ? 'new-password' : 'current-password'"
                   maxlength="128" :placeholder="registering ? '至少8个字符' : '请输入密码'" show-password />
        </ElFormItem>
        <ElAlert v-if="failure" class="form-alert" :title="failure" type="error" :closable="false" show-icon />
        <ElAlert v-if="notice" class="form-alert" :title="notice" type="success" :closable="false" show-icon />
        <ElButton class="full-button" type="primary" native-type="submit" :loading="busy">
          {{ registering ? '创建账号' : '登录' }} <span aria-hidden="true">→</span>
        </ElButton>
      </ElForm>
      <div class="login-demo">
        <button v-if="!registering" class="text-button accent-link" type="button" :disabled="busy" @click="useDemo">填入演示账号</button>
        <button class="preference-button background-toggle" type="button" :aria-pressed="!videoEnabled"
                :disabled="reduceMotion || videoUnavailable" @click="toggleBackground">
          {{ videoEnabled ? '取消动态背景' : reduceMotion ? '动态背景已暂停' : videoUnavailable ? '视频无法播放' : '启用动态背景' }}
        </button>
      </div>
    </div>
  </section>
</template>
