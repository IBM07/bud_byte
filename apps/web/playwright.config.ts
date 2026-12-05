import { defineConfig, devices } from "@playwright/test";

const PORT = Number(process.env.WEB_PORT ?? 3100);
const MOCK_API_PORT = Number(process.env.MOCK_API_PORT ?? 8765);

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  // 10 browsers (the default on a 20-thread laptop) starve the single Next server and
  // cause goto timeouts; 4 keeps runs fast and stable. CI uses its own default.
  workers: process.env.CI ? undefined : 4,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? `http://localhost:${PORT}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    // Expected times in the specs assume the mock account's zone; a test browser in another
    // zone would save its own (TimezoneSync). timezone.spec.ts overrides this on purpose.
    timezoneId: "Europe/London",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  // When E2E_BASE_URL is set (e.g. a Vercel preview) we test that instead of local servers.
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : [
        {
          command: "node e2e/mock-api.mjs",
          url: `http://localhost:${MOCK_API_PORT}/healthz`,
          env: { MOCK_API_PORT: String(MOCK_API_PORT), WEB_PORT: String(PORT) },
          reuseExistingServer: !process.env.CI,
        },
        {
          command: `pnpm build && pnpm start --port ${PORT}`,
          url: `http://localhost:${PORT}`,
          env: { API_BASE_URL: `http://localhost:${MOCK_API_PORT}` },
          timeout: 180_000,
          reuseExistingServer: !process.env.CI,
        },
      ],
});
