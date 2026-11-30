import { defineConfig } from 'vite'

// @vitejs/plugin-react は入れない（HMR の Fast Refresh が無いだけで、JSX 変換は esbuild で足りる）
export default defineConfig({
  esbuild: { jsx: 'automatic' },
  server: { proxy: { '/api': 'http://localhost:8000' } },
})
