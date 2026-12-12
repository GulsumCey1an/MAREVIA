import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev server proxy target (the launcher sets MAREVIA_API when the backend runs on another port).
const api = process.env.MAREVIA_API ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  // Source fingerprint injected by the launcher; the UI compares it with /api/health to detect stale bundles.
  define: { __MAREVIA_BUILD__: JSON.stringify(process.env.MAREVIA_BUILD_FP ?? "dev") },
  server: { host: "127.0.0.1", port: 5173, strictPort: true, proxy: { "/api": api } },
  build: { chunkSizeWarningLimit: 2000 },
});
