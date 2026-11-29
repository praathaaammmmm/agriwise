import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The browser talks only to this origin. /api is proxied to the api container.
const apiProxy = {
  "/api": {
    target: "http://api:8000",
    changeOrigin: true,
    rewrite: (path: string) => path.replace(/^\/api/, ""),
  },
};

export default defineConfig({
  plugins: [react()],
  server: { proxy: apiProxy },
  preview: { proxy: apiProxy },
});
