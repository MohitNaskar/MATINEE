import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  reporter: 'list',

  use: {
    baseURL: 'http://localhost:5175',
    trace: 'on-first-retry',
  },

  webServer: {
    command: 'npm run dev -- --port 5175',
    port: 5175,
    reuseExistingServer: false,
    env: { VITE_USE_MOCK: 'true' },
    timeout: 30000,
  },

  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
})
