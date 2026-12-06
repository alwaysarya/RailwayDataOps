import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const BACKEND = 'http://127.0.0.1:5000';

export default defineConfig({
  plugins: [react()],
  base: './',
  server: {
    // Keep the default aligned with the project launch instructions.
    port: 3000,
    // Respect RAILGUARD_OPEN_BROWSER=false so start.ps1 can control the browser.
    open: process.env.RAILGUARD_OPEN_BROWSER !== 'false',
    proxy: {
      '/api': { target: BACKEND, changeOrigin: true },
      '/health': { target: BACKEND, changeOrigin: true },
      '/ready': { target: BACKEND, changeOrigin: true },
      '/live': { target: BACKEND, changeOrigin: true },
    },
  },
  build: {
    outDir: 'dist',
    assetsDir: 'assets',
    sourcemap: false,
  },
});
