import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { smaller } from "./plugins/smaller";

export default defineConfig({
  plugins: [react(), smaller()],
  server: {
    proxy: {
      "/ws": { target: "ws://127.0.0.1:8000", ws: true },
      "/api": "http://127.0.0.1:8000",
    },
  },
});
