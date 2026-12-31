import { expect, test } from '@playwright/test'

test('keeps export locked until the last of three checks and workflow confirmation', async ({
  page,
}) => {
  const id = 'd'.repeat(32)
  const targets = ['windows', 'ubuntu', 'macos']
  let finished = 2
  let ready = false
  await page.route('**/api/web/runs/' + id, async (route) => {
    const results = targets.map((target, i) => ({
      target,
      browser: target,
      status: i < finished ? 'passed' : 'running',
      screenshot: false,
      failures: [],
      log: [],
    }))
    await route.fulfill({
      json: {
        id,
        targets,
        results,
        report_ready: ready,
        status: ready ? 'passed' : 'running',
        check: { url: 'https://example.org/', viewport: 'desktop' },
        created_at: '2026-01-01T00:00:00Z',
        repository: 'owner/project',
        workflow_id: 789,
      },
    })
  })
  await page.goto('/#/websites/' + id)
  const button = page.getByRole('button', { name: 'Export report' })
  await expect(page.getByText(/2 of 3 finished/)).toBeVisible()
  await expect(button).toBeDisabled()
  finished = 3
  await expect(
    page.getByText('Waiting for final workflow confirmation.'),
  ).toBeVisible()
  await expect(button).toBeDisabled()
  ready = true
  await expect(button).toBeEnabled()
  await expect(page.getByText(/3 of 3 finished/)).toBeVisible()
})

test('website checks require explicit permission before a public dispatch', async ({
  page,
}) => {
  await page.goto('/#/websites')
  await page.getByLabel('Website URL').fill('https://example.org/')
  await page.getByRole('button', { name: 'Select all' }).click()
  await expect(page.getByText('Public GitHub repository')).toBeVisible()
  const start = page.getByRole('button', { name: 'Run website check' })
  await expect(start).toBeDisabled()
  await page.getByRole('checkbox', { name: /I agree/ }).check()
  await page
    .getByRole('textbox', { name: 'Expected text (optional)' })
    .fill('Hello')
  await expect(
    page.getByRole('checkbox', { name: /I agree/ }),
  ).not.toBeChecked()
  await expect(start).toBeDisabled()
})

test('runs a real localhost check in Edge and opens its saved evidence from the dashboard', async ({
  page,
}) => {
  test.skip(
    process.platform !== 'win32',
    'The local desktop target is Microsoft Edge on Windows',
  )
  await page.goto('/#/websites')
  await page.getByLabel('Website URL').fill('http://127.0.0.1:5174/')
  await page.getByLabel('Expected text').fill('Dashboard')
  await page.getByRole('button', { name: 'Run website check' }).click()
  await expect(page.getByText('All page checks passed')).toBeVisible({
    timeout: 45000,
  })
  await expect(
    page.getByRole('img', { name: 'Windows screenshot' }),
  ).toBeVisible()
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export report' }).click()
  expect((await download).suggestedFilename()).toMatch(/\.zip$/)
  await page.goto('/#/dashboard')
  const run = page.getByRole('button', { name: /127\.0\.0\.1:5174/ })
  await expect(run).toBeVisible()
  await run.click()
  await expect(page.getByText('All page checks passed')).toBeVisible()
})
