import { expect, test } from '@playwright/test'

test('shows real host metrics and lets the user navigate with the keyboard', async ({
  page,
  request,
}) => {
  await page.goto('/')
  await expect(
    page.getByRole('heading', { name: 'Dashboard', exact: true }),
  ).toBeVisible()
  await expect(page.locator('.status-pill')).toHaveText('Online')
  const response = await request.get('/api/host', {
    headers: { 'X-OmniOS-Client': 'workspace' },
  })
  expect(response.ok()).toBeTruthy()
  const host = await response.json()
  await expect(page.locator('.hero-tags')).toContainText(
    host.cpu_count + ' logical cores',
  )
  await page.getByLabel('Resource chart time range').selectOption('300')
  await expect(
    page.getByRole('img', { name: /last 300 seconds/ }),
  ).toBeVisible()
  await page.keyboard.press('Control+k')
  await page.getByLabel('Find a workspace page').fill('snapshot')
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/#\/snapshots$/)
})

test('persists theme and keeps navigation reachable on a narrow screen', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByRole('button', { name: 'Switch theme' }).click()
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await page.getByRole('button', { name: 'Show navigation' }).click()
  await page.getByRole('link', { name: 'Settings', exact: true }).click()
  await expect(
    page.getByRole('heading', { name: 'Settings', exact: true }),
  ).toBeVisible()
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390)
})

test('rejects unauthenticated cross-origin browser proxy access', async ({
  request,
}) => {
  expect((await request.get('/api/host')).status()).toBe(403)
  expect(
    (
      await request.get('/api/host', {
        headers: {
          'X-OmniOS-Client': 'workspace',
          origin: 'https://example.org',
        },
      })
    ).status(),
  ).toBe(403)
})
