import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { firstScreen } from "./plugins/first-screen";
import { smaller } from "./plugins/smaller";

export default defineConfig({
  plugins: [react(), firstScreen(), smaller()],
  build: {
    rolldownOptions: {
      output: {
        // It hardly ever changes, so a visitor who comes back after a new version still has it.
        codeSplitting: { groups: [{ name: "react", test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/ }] },
      },
    },
  },
  server: {
    proxy: {
      "/ws": { target: "ws://127.0.0.1:8000", ws: true },
      "/api": "http://127.0.0.1:8000",
    },
  },
});
