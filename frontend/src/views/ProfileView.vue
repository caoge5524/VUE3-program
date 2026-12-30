<script setup>
import { computed, ref } from 'vue'
import { ElButton, ElForm, ElFormItem, ElInput } from 'element-plus'
import { useAuth } from '@/stores/auth'

const auth = useAuth()
const displayName = ref(auth.user?.display_name || '')
const saving = ref(false)
const notice = ref('')
const failure = ref('')
const avatar = computed(() => Array.from(auth.user?.display_name || auth.user?.username || '旅')[0])
const changed = computed(() => displayName.value.trim() !== auth.user?.display_name)

async function save() {
  if (saving.value || !changed.value) return
  notice.value = ''
  failure.value = ''
  const name = displayName.value.trim()
  if (!name) {
    failure.value = '请输入显示名称'
    return
  }
  saving.value = true
  try {
    await auth.updateProfile(name)
    if (auth.user) {
      displayName.value = auth.user.display_name
      notice.value = '个人信息已保存'
    }
  } catch (error) {
    failure.value = error.message
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <section v-if="auth.user" class="site-width page-section">
    <div class="page-heading"><div><h1>个人信息</h1><p>查看账号并修改显示名称。</p></div></div>
    <div class="profile-layout">
      <aside class="profile-card">
        <div class="profile-avatar" aria-hidden="true">{{ avatar }}</div>
        <h2>{{ auth.user.display_name }}</h2>
        <p>{{ auth.user.id_number_masked || '未登记身份证号' }}</p>
        <RouterLink class="outline-link" :to="{ name: 'orders' }">查看我的订单 <span aria-hidden="true">→</span></RouterLink>
      </aside>
      <ElForm class="panel profile-form" label-position="top" @submit.prevent="save">
        <h2>账号资料</h2>
        <ElFormItem label="身份证号"><ElInput :model-value="auth.user.id_number_masked || '未登记身份证号'" readonly /></ElFormItem>
        <ElFormItem label="显示名称" :error="failure">
          <ElInput v-model="displayName" :disabled="saving" maxlength="60" show-word-limit autocomplete="nickname"
                   @input="notice = ''; failure = ''" />
        </ElFormItem>
        <div class="profile-actions">
          <ElButton type="primary" native-type="submit" :loading="saving" :disabled="!changed">保存个人信息</ElButton>
          <span v-if="notice" class="success-message" role="status">{{ notice }}</span>
        </div>
      </ElForm>
    </div>
  </section>
</template>
