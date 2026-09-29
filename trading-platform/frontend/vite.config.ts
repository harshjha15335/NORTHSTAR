import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  // Keep the same same-origin API contract when validating the built bundle.
  // `vite preview` does not inherit `server.proxy` automatically.
  preview: {
    host: '127.0.0.1',
    port: 4174,
    proxy: { '/api': { target: 'http://127.0.0.1:8010', changeOrigin: true } },
  },
  server: {
    host: '127.0.0.1',
    port: 5174,
    proxy: { '/api': { target: 'http://127.0.0.1:8010', changeOrigin: true } },
  },
})
