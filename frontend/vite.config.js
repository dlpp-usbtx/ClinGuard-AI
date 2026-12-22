import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// ClinGuard AI — Vite config. The dev server only talks to the local FastAPI
// backend (http://localhost:8000); no third-party hosts are contacted.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    fs: {
      // Needed to import the shared sample dialogues from ../data/sample_dialogues
      allow: [".."],
    },
  },
  preview: {
    port: 4173,
    strictPort: true,
  },
  build: {
    outDir: "dist",
    sourcemap: false,
  },
});
