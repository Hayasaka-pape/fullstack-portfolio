import { defineConfig } from 'vite'

// @vitejs/plugin-react は入れず、esbuild の JSX 変換だけで足りる
export default defineConfig({
  esbuild: { jsx: 'automatic' },
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
})
