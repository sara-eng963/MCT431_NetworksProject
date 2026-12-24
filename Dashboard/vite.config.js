import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The gateway serves the built files, so the demo PC does not need Node.js.
export default defineConfig({
  plugins: [react()],
  build: { outDir: '../Gateway/static/dashboard', emptyOutDir: true },
  server: { proxy: { '/api': 'http://127.0.0.1:8000', '/sounds': 'http://127.0.0.1:8000', '/ws': { target: 'ws://127.0.0.1:8000', ws: true } } },
})
