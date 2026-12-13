import { defineConfig } from "@playwright/test";

const port = 8123;

export default defineConfig({
  testDir: "e2e",
  workers: 1, // one backend with one job at a time
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    channel: "msedge", // already part of Windows, so no browser is downloaded
    permissions: ["clipboard-read", "clipboard-write"],
    screenshot: "only-on-failure",
  },
  webServer: {
    command: `uv run --project ../backend python e2e/server.py ${port}`,
    url: `http://127.0.0.1:${port}/health`,
  },
});
