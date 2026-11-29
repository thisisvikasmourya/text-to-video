import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const target = 'http://127.0.0.1:8787'
export default defineConfig({
  plugins: [react()],
  // Safari 17 needs -webkit-backdrop-filter, Chrome needs the standard property
  build: { cssTarget: ['chrome120', 'safari17', 'firefox128'] },
  server: { proxy: { '/api': { target, changeOrigin: true }, '/media': { target, changeOrigin: true } } },
})
