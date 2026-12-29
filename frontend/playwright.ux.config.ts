import { defineConfig } from '@playwright/test'

const production = process.env.UX_PRODUCTION === '1'
const port = production ? 4012 : 4010

export default defineConfig({
  testDir: './ux-tests',
  testMatch: '**/*.e2e.ts',
  outputDir: './test-results/ux',
  workers: 1,
  timeout: 45000,
  use: { baseURL: `http://localhost:${port}`, channel: 'msedge', headless: true, trace: 'retain-on-failure' },
  webServer: {
    command: production
      ? 'node scripts/start-ux-production.js'
      : 'node node_modules/next/dist/bin/next dev -p 4010',
    url: `http://localhost:${port}/products/search`,
    reuseExistingServer: !production && !process.env.CI,
    timeout: 120000,
  },
})
