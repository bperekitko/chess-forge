import { defineConfig } from "@playwright/test";

const baseURL = "http://127.0.0.1:18765";

export default defineConfig({
  testDir: "./e2e",
  use: { baseURL },
  webServer: [18765, 18766, 18767, 18768, 18769].map((port) => ({
    command: `bash ../scripts/test-server.sh ${port}`,
    url: `http://127.0.0.1:${port}/api/health`,
    gracefulShutdown: { signal: "SIGTERM", timeout: 5000 },
  })),
});
