import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  return {
    plugins: [react()],
    define: {
      __PREVIEW_MODE__: JSON.stringify(env.VITE_PREVIEW_MODE !== 'false'),
      // An explicitly empty VITE_API_BASE_URL means same-origin requests through the dev proxy below.
      __API_BASE_URL__: JSON.stringify(env.VITE_API_BASE_URL ?? 'http://localhost:8000'),
    },
    server: {
      proxy: {
        '/api': { target: env.VITE_DEV_API_PROXY_TARGET || 'http://127.0.0.1:8000', changeOrigin: false },
      },
    },
  }
})
