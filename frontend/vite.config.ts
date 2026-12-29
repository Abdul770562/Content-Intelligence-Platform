import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// During development Vite serves the interface and passes API calls on to the backend.
const api = process.env.GROUNDWORK_API ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: Object.fromEntries(
      ["/health", "/setup", "/sources", "/runs", "/sentences", "/platforms", "/voice", "/niche"].map((path) => [path, api]),
    ),
  },
});
