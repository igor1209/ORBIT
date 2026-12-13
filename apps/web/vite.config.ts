/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const apiTarget = process.env.ORBIT_API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // Same-origin in dev and prod (Nginx in Docker): no CORS surface.
    proxy: {
      "/api": apiTarget,
      "/health": apiTarget,
      "/hooks": apiTarget,
      "/docs": apiTarget,
      "/openapi.json": apiTarget,
    },
  },
  test: { environment: "jsdom", globals: false },
});
