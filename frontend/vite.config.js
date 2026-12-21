import { fileURLToPath, URL } from 'node:url'
import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const lowMemoryBuild = process.env.KNOWLEDGE_LOW_MEMORY_BUILD === '1'
  // Where to forward `/api` calls during `npm run dev`.
  // Default to the existing port-80 environment instead of starting or
  // targeting a separate backend port from the browser-facing route.
  const proxyTarget = env.VITE_PROXY_TARGET || 'http://localhost'

  return {
    plugins: [vue()],
    resolve: {
      alias: {
        '@': fileURLToPath(new URL('./src', import.meta.url)),
      },
    },
    server: {
      host: '0.0.0.0',
      port: 5173,
      proxy: {
        '/api': {
          target: proxyTarget,
          changeOrigin: true,
        },
      },
    },
    build: {
      outDir: 'dist',
      // Avoid parallel gzip size reporting on the shared small-memory host.
      reportCompressedSize: false,
      chunkSizeWarningLimit: 1500,
      rollupOptions: {
        output: {
          manualChunks: lowMemoryBuild ? undefined : function manualChunks(id) {
            if (!id.includes('node_modules')) {
              return undefined
            }
            if (id.includes('/vditor/')) return 'knowledge-editor'
            if (/\/(markdown-it|dompurify|highlight\.js)\//.test(id)) return 'knowledge-renderer'
            if (
              id.includes('/vue') ||
              id.includes('/pinia') ||
              id.includes('/element-plus') ||
              id.includes('/@element-plus')
            ) {
              return 'vendor-ui'
            }
            if (id.includes('/echarts')) {
              return 'vendor-echarts'
            }
            if (id.includes('/xterm')) {
              return 'vendor-terminal'
            }
            return 'vendor'
          },
        },
      },
    },
  }
})
