import { defineConfig } from "@playwright/test";

const baseURL = "http://127.0.0.1:18765";

export default defineConfig({
  testDir: "./e2e",
  use: { baseURL },
  webServer: {
    command: "bash ../scripts/test-server.sh",
    url: `${baseURL}/api/health`,
    gracefulShutdown: { signal: "SIGTERM", timeout: 5000 },
  },
});
