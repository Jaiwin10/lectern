import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { '/api': 'http://127.0.0.1:8420', '/privacy': 'http://127.0.0.1:8420' } },
  // Two pages: the teacher's app, and the small quiz page for students' phones.
  build: { rollupOptions: { input: { main: 'index.html', join: 'join.html' } } },
})
