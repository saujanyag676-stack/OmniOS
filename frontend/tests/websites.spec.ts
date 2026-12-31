import { expect, test } from '@playwright/test'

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
