// SPDX-License-Identifier: AGPL-3.0-or-later
import { defineConfig, devices } from "@playwright/test";

const CI = !!process.env.CI;
const A11Y = !!process.env.A11Y;

// Firefox is the default browser for this suite - it runs every spec. Chromium only picks up
// specs/tests tagged @smoke (see tests/*.spec.ts), so cross-browser coverage grows deliberately
// rather than doubling run time by default.
export default defineConfig({
  testDir: "./tests",
  fullyParallel: true,
  forbidOnly: CI,
  retries: CI ? 1 : 0,
  reporter: CI ? [["html", { open: "never" }], ["github"]] : "list",
  use: {
    trace: "retain-on-failure",
  },
  projects: [
    { name: "setup", testMatch: /.*\.setup\.ts/ },
    {
      name: "firefox",
      use: { ...devices["Desktop Firefox"] },
      dependencies: ["setup"],
      testMatch: /.*\.spec\.ts/,
    },
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
      dependencies: ["setup"],
      testMatch: /.*\.spec\.ts/,
      grep: /@smoke/,
    },
    ...(A11Y
      ? [
          { name: "a11y-seed", testMatch: /a11y-seed\.ts/ },
          {
            name: "a11y",
            use: { ...devices["Desktop Firefox"] },
            dependencies: ["a11y-seed"],
            testMatch: /.*\.a11y\.ts/,
          },
        ]
      : []),
  ],
  // Boots the whole stack the suite needs, identically in CI and locally. reuseExistingServer
  // means a dev who already has `make dev` running doesn't get a second set of servers - see
  // CLAUDE.md's Dev environment section.
  webServer: [
    {
      command: "uv run uvicorn app.main:app --port 8000",
      cwd: "../../backend",
      url: "http://localhost:8000/health",
      reuseExistingServer: !CI,
      timeout: 60_000,
      // A real RESEND_KEY in backend/.env makes signup call the live Resend API for e2e's
      // throwaway addresses, which fails and 500s auth.setup.ts - force it off here regardless
      // of local config. Only helps when this command actually spawns the backend (`make
      // test-e2e` also frees port 8000 first so that's always true, not just in CI).
      env: { RESEND_KEY: "", RATE_LIMIT_MULTIPLIER: "1000" },
    },
    {
      command: A11Y
        ? "pnpm --filter @pyxie/app exec vite build && pnpm --filter @pyxie/app exec vite preview --port 5173 --strictPort --open false"
        : "pnpm --filter @pyxie/app dev",
      cwd: "..",
      url: "http://localhost:5173",
      reuseExistingServer: !CI,
      timeout: 60_000,
    },
    ...(A11Y
      ? []
      : [
          {
            command: "pnpm --filter @pyxie/admin dev",
            cwd: "..",
            url: "http://localhost:5174",
            reuseExistingServer: !CI,
            timeout: 60_000,
          },
        ]),
  ],
});
