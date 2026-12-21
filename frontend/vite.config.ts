import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { appWorker } from './pwa-build.mjs'
const local = (name: string) => fileURLToPath(new URL('./' + name, import.meta.url))

export default defineConfig(({ mode }) => {
  const client = mode === 'app' ? 'app' : 'admin'
  return {
    root: local(client),
    plugins: [react(), ...(client === 'app' ? [appWorker()] : [])],
    resolve: { alias: { '@': local('app/src') } },
    css: { postcss: local('.') },
    build: {
      outDir: local('dist/' + client),
      emptyOutDir: true,
      rollupOptions: {
        output: {
          manualChunks: {
            charts: ['recharts'],
            react: ['react', 'react-dom', 'react-router-dom', '@tanstack/react-query'],
          },
        },
      },
    },
    server: {
      fs: { allow: [local('.')] },
      proxy: {
        ...(client === 'admin' ? { '/movements/': 'http://127.0.0.1:5174' } : {}),
        [client === 'admin' ? '/api/v1/admin' : '^/api/v1/(?!admin/)']: 'http://127.0.0.1:8000',
      },
    },
  }
})
