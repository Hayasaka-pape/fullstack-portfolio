import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// API_URL is overridden in docker-compose (http://backend:8000).
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy: { "/api": process.env.API_URL ?? "http://localhost:8000" },
  },
});
