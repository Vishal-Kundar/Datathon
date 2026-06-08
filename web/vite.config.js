import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Dev proxy: /api -> analytics service (override with VITE_API_BASE in prod).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { '/api': { target: 'http://localhost:9001', changeOrigin: true, rewrite: p => p.replace(/^\/api/, '') } },
  },
})
