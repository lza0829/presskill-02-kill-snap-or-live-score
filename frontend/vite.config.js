import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 本地 dev：/api 代理到后端（默认 12900，与 docker-compose 的 api 端口一致）。
// 容器化构建走 nginx.conf 的 /api 代理，不受此配置影响。
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.VITE_API_TARGET || "http://127.0.0.1:12900",
        changeOrigin: true,
      },
    },
  },
});
