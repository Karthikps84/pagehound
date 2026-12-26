import { defineConfig, devices } from "@playwright/test";

// The real web app against the real API, with stand-in models (backend/tests/e2e_server.py): no keys needed.
// PYTHON overrides how the API is started when the backend is not managed by uv.
const python = process.env.PYTHON ?? "uv run python";

export default defineConfig({
  testDir: "./e2e",
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  use: { baseURL: "http://localhost:3020", trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "phone", use: { ...devices["Pixel 7"] } },
  ],
  webServer: [
    { command: `${python} tests/e2e_server.py 8020`, cwd: "../backend", url: "http://127.0.0.1:8020/health", timeout: 120_000 },
    {
      command: "npm run build && npm run start -- -p 3020",
      url: "http://localhost:3020",
      env: { NEXT_PUBLIC_API_URL: "http://127.0.0.1:8020" },
      timeout: 180_000,
    },
  ],
});
