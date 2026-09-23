import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
export default defineConfig({
  plugins: [react()],
  server: { proxy: {
    '/auth': 'http://localhost:8000', '/inspections': 'http://localhost:8000',
    '/inspection': 'http://localhost:8000', '/rules': 'http://localhost:8000',
    '/report': 'http://localhost:8000', '/uploads': 'http://localhost:8000',
    '/dashboard': 'http://localhost:8000', '/system': 'http://localhost:8000',
    '/review-queue': 'http://localhost:8000'
  }}
})
