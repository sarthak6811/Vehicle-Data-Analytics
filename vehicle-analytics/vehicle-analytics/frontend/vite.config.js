import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev proxy: browser talks only to :5173; /api -> Express API, /hls -> MediaMTX HLS (no CORS issues).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://localhost:4000",
      "/hls": { target: "http://localhost:8888", rewrite: (p) => p.replace(/^\/hls/, "") },
    },
  },
});
