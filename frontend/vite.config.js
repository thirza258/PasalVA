import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const BACKEND = process.env.VITE_BACKEND_ORIGIN || 'http://127.0.0.1:8050'

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
  ],
  server: {
    port: 5190,
    host: '0.0.0.0',
    allowedHosts: ['law.nevatal.id', '.nevatal.id', 'localhost', '127.0.0.1'],
    proxy: {
      '/chat': { target: BACKEND, changeOrigin: true },
      '/legal': { target: BACKEND, changeOrigin: true },
      '/api': { target: BACKEND, changeOrigin: true },
      '/history': { target: BACKEND, changeOrigin: true },
      '/admin': { target: BACKEND, changeOrigin: true },
      '/health': { target: BACKEND, changeOrigin: true },
      '/ready': { target: BACKEND, changeOrigin: true },
    },
  },
  preview: {
    port: 5190,
    host: '0.0.0.0',
    allowedHosts: ['law.nevatal.id', '.nevatal.id', 'localhost', '127.0.0.1'],
    proxy: {
      '/chat': { target: BACKEND, changeOrigin: true },
      '/legal': { target: BACKEND, changeOrigin: true },
      '/api': { target: BACKEND, changeOrigin: true },
      '/history': { target: BACKEND, changeOrigin: true },
      '/admin': { target: BACKEND, changeOrigin: true },
      '/health': { target: BACKEND, changeOrigin: true },
      '/ready': { target: BACKEND, changeOrigin: true },
    },
  },
})
