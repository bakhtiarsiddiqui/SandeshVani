import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: './src/setupTests.js',
    css: false,
    // vmForks runs workers in-process via VM contexts instead of spawning OS child
    // processes, eliminating the fork startup timeout that occurs under memory pressure.
    pool: 'vmForks',
    // singleFork is a top-level option in Vitest 4+ (poolOptions was removed).
    // One fork at a time prevents concurrent JSDOM initialisation from
    // saturating the compressed-memory pool on the development machine.
    singleFork: true,
  },
})
