import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev server proxies the local API (override with URJASETU_API=http://127.0.0.1:8010 if 8000 is taken);
// the production build is served by FastAPI at the same origin.
const api = process.env.URJASETU_API ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": api } },
  build: {
    outDir: "dist",
    sourcemap: false,
    chunkSizeWarningLimit: 600,
    rollupOptions: {
      output: {
        // React in its own long-lived vendor chunk; Recharts stays in the lazily loaded simulator chunk.
        manualChunks(id: string) {
          if (/node_modules\/(react|react-dom|scheduler)\//.test(id)) return "react";
          return undefined;
        },
      },
    },
  },
});
