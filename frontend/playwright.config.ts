import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: 'e2e',
  timeout: 90000,
  workers: 1,
  expect: { timeout: 15000 },
  use: {
    baseURL: process.env.E2E_URL || 'http://127.0.0.1:8102',
    channel: process.env.CHROME_CHANNEL || undefined,
    viewport: { width: 1440, height: 980 },
    screenshot: 'only-on-failure',
    // Traces contain passwords, cookies and the customer records opened by staff.
    trace: 'off',
  },
})
