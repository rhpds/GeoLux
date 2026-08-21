import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

const API_TARGET = process.env.GEOLUX_API_URL || 'http://localhost:8091';
const DEV_API_KEY = process.env.GEOLUX_API_KEY || '';

const proxyTarget = {
  target: API_TARGET,
  headers: DEV_API_KEY ? { 'X-API-Key': DEV_API_KEY } : {},
};

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 3001,
    proxy: {
      '/health': proxyTarget,
      '/mode': proxyTarget,
      '/stability': proxyTarget,
      '/hypotheses': proxyTarget,
      '/classify': proxyTarget,
      '/mpc': proxyTarget,
      '/deepfield': proxyTarget,
      '/launchpad': proxyTarget,
      '/scenarios': proxyTarget,
      '/integration': proxyTarget,
      '/governance': proxyTarget,
    },
  },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: './vitest.setup.ts',
  },
});
