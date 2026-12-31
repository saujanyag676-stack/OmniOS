import { defineConfig } from '@playwright/test'
import { fileURLToPath } from 'node:url'
import { tmpdir } from 'node:os'
import { mkdtempSync } from 'node:fs'
import { join } from 'node:path'

const workspace = fileURLToPath(new URL('..', import.meta.url))
export default defineConfig({
  testDir: './tests',
  timeout: 45000,
  expect: { timeout: 15000 },
  use: {
    baseURL: 'http://127.0.0.1:5174',
    channel:
      process.env.PLAYWRIGHT_CHANNEL ||
      (process.platform === 'win32' ? 'msedge' : undefined),
    trace: 'retain-on-failure',
    viewport: { width: 1440, height: 960 },
  },
  webServer: {
    command: 'npm run dev -- --port 5174',
    cwd: workspace,
    url: 'http://127.0.0.1:5174',
    env: {
      OMNIOS_DATA_DIR:
        process.env.OMNIOS_E2E_DATA ||
        mkdtempSync(join(tmpdir(), 'omnios-ui-')),
    },
    reuseExistingServer: !process.env.CI,
    timeout: 60000,
  },
})
