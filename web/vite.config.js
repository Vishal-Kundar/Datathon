import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Dev proxy: /api -> analytics service (override with VITE_API_BASE in prod).
// base './': Catalyst Web Hosting serves the client under /app/, so asset URLs must be
// relative — an absolute /assets/... 404s at the domain root (blank page, found live 2026-07-10).
export default defineConfig({
  base: './',
  plugins: [react()],
  server: {
    port: 5173,
    // src/catalog.js imports ../../nl-routing/templates.json so the Browse catalogue is
    // generated from the router's own source of truth. The dev server refuses reads above
    // the project root unless the parent is allowed; the production build resolves it fine.
    fs: { allow: ['..'] },
    proxy: { '/api': { target: 'http://localhost:9001', changeOrigin: true, rewrite: p => p.replace(/^\/api/, '') } },
  },
})
