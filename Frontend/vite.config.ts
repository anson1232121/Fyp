import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
// Vite configuration for React + TypeScript project
export default defineConfig({
  server: {
    port: 5173,
    host: true,
  },
  plugins: [react()],
})


