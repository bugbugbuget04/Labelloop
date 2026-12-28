import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Locally, /api/... is passed on to the API on port 8000 (same idea as vercel.json in
// production), so the browser sees one site and keeps the login cookie.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": { target: "http://localhost:8000", rewrite: (path) => path.replace(/^\/api/, "") },
    },
  },
});
