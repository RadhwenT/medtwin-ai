import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// En développement, /api part vers FastAPI. En démo, FastAPI sert directement le dossier dist.
export default defineConfig({
  plugins: [react()],
  build: { target: ['chrome91', 'safari15'] }, // fonctionne aussi dans un WebView Android un peu ancien
  server: { proxy: { '/api': { target: 'http://127.0.0.1:8000', ws: true } } },
})
