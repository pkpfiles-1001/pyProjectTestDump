import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const backend = "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  envDir: "..",
  server: {
    port: 5173,
    proxy: {
      "/customers": backend,
      "/tickets": backend,
      "/chat": backend,
      "/documents": backend,
      "/approvals": backend,
      "/manager": backend,
      "/health": backend,
    },
  },
});
