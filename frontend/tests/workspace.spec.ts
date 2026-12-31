import { expect, test } from '@playwright/test'

test('analyzes a pasted compatibility error with the local backend', async ({
  page,
}) => {
  await page.goto('/#/assistant')
  await page
    .getByLabel('Error log')
    .fill("FileNotFoundError: no such file or directory: 'Fixtures/Input.json'")
  await page.getByRole('button', { name: 'Analyze errors' }).click()
  await expect(
    page.getByText('A path may resolve differently on this guest.'),
  ).toBeVisible()
  await expect(page.getByText('Tests to verify', { exact: true })).toBeVisible()
  await expect(page.getByLabel('Analysis method')).toHaveValue('local')
  await page.getByLabel('Analysis method').selectOption('local_model')
  await expect(page.getByRole('button', { name: /Download model/ })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Analyze errors' })).toBeDisabled()
})

test('configures test sources and presets and inspects the installation catalog', async ({
  page,
}) => {
  await page.goto('/#/testing')
  await page.getByRole('button', { name: 'New test run', exact: true }).click()
  await expect(page.getByLabel('Local project directory')).toBeVisible()
  await page.getByRole('button', { name: 'Git repository' }).click()
  await page
    .getByLabel('HTTPS repository URL')
    .fill('https://example.org/projects/demo')
  await page.getByLabel('Test runner').selectOption('script')
  await page.getByLabel('Arguments').fill('scripts/smoke.sh')
  await expect(
    page.getByRole('button', { name: 'Run tests', exact: true }),
  ).toBeDisabled()
  await page.goto('/#/create')
  await expect(page.getByText('dl-cdn.alpinelinux.org')).toBeVisible()
  await page.getByRole('button', { name: 'Import ISO', exact: true }).click()
  await expect(page.getByLabel('Local ISO path')).toBeVisible()
  await expect(page.getByLabel("Publisher's SHA-256 checksum")).toBeVisible()
})
