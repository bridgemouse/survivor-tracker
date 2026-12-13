import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': process.env.API_TARGET || 'http://localhost:8200', '/img': process.env.API_TARGET || 'http://localhost:8200' } },
  test: { environment: 'jsdom', setupFiles: './src/setupTests.js', globals: true },
});
