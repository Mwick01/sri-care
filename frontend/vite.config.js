import { defineConfig } from 'vite';
export default defineConfig({
  server: { proxy: { '/api': 'http://localhost:8080', '/gateway': 'http://localhost:8080' } },
  esbuild: { jsx: 'automatic' },
});
