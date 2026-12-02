import { defineConfig } from 'vite';

const proxy = { '/api': 'http://127.0.0.1:8000' };

export default defineConfig({
  server: { host: '127.0.0.1', strictPort: true, proxy },
  build: { rollupOptions: { output: { manualChunks: { charts: ['recharts'] } } } },
  preview: { host: '127.0.0.1', strictPort: true, proxy },
});
