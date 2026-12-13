import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// En desarrollo la API corre aparte (analizador-servicios-web, puerto 8765).
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { '/api': 'http://127.0.0.1:8765' } },
})
