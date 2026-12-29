import { fileURLToPath, URL } from 'node:url'

import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  // 开发和本地预览共用同源 API 代理，以便浏览器发送会话 Cookie。
  const proxy = { '/api': env.API_PROXY_TARGET || 'http://127.0.0.1:8010' }
  return {
    plugins: [vue()],
    resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
    server: { proxy },
    preview: { proxy },
    build: {
      rolldownOptions: {
        output: { codeSplitting: { groups: [{ name: 'element-plus', test: /node_modules[\\/]element-plus/ }] } },
      },
    },
  }
})
