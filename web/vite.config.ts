import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 개발 중에는 vite(5173)가 화면을, 파이썬 서버가 /api를 맡는다. 배포는 npm run build → 파이썬 서버가 dist를 그대로 낸다
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": { target: "http://127.0.0.1:8421", changeOrigin: true } } },
});
