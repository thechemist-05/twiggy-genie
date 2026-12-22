import { defineConfig, devices } from "@playwright/test";

const desktop = { ...devices["Desktop Chrome"], channel: "chrome" };
const phone = { ...devices["Pixel 7"], channel: "chrome" };

/** Runs the built app against the real backend, on a throwaway database. Needs `npm run build`. */
export default defineConfig({
  testDir: "tests",
  fullyParallel: true,
  workers: 3,
  forbidOnly: Boolean(process.env.CI),
  timeout: 30_000,
  expect: { timeout: 8000 },
  reporter: "list",
  use: { baseURL: "http://localhost:3100", channel: "chrome", trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: desktop, grepInvert: /@clock/ },
    { name: "phone", use: phone, grepInvert: /@clock/ },
    // These move the server's clock, which every test shares, so they run after the rest.
    {
      name: "desktop clock",
      use: desktop,
      grep: /@clock/,
      dependencies: ["desktop", "phone"],
      workers: 1,
    },
    {
      name: "phone clock",
      use: phone,
      grep: /@clock/,
      dependencies: ["desktop clock"],
      workers: 1,
    },
  ],
  webServer: [
    {
      command: "uv run python -m tests.browser_server",
      cwd: "../backend",
      url: "http://127.0.0.1:8127/readyz",
      gracefulShutdown: { signal: "SIGTERM", timeout: 10_000 },
      reuseExistingServer: !process.env.CI,
    },
    {
      command: "npx next start -p 3100",
      env: { BACKEND_URL: "http://127.0.0.1:8127", INSECURE_COOKIES: "true" },
      url: "http://localhost:3100/welcome",
      reuseExistingServer: !process.env.CI,
    },
  ],
});
