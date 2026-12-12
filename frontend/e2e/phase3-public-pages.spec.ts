import { expect, test } from '@playwright/test'

test('forgot-password page renders and validates the email field', async ({ page }) => {
  await page.goto('/forgot-password')
  await expect(page.getByRole('heading', { name: /reset your password/i })).toBeVisible()
  await expect(page.getByLabel(/work email/i)).toBeVisible()
  await expect(page.getByRole('button', { name: /send reset link/i })).toBeVisible()
})

test('accept-invite without a token explains the problem', async ({ page }) => {
  await page.goto('/accept-invite')
  await expect(page.getByRole('alert')).toContainText(/missing its token|invalid|expired/i)
})

test('privacy and terms pages are public and carry the not-legal-advice notice', async ({ page }) => {
  for (const path of ['/privacy', '/terms']) {
    await page.goto(path)
    await expect(page.getByRole('note')).toContainText(/not legal advice/i)
  }
})

test('login page links to password reset', async ({ page }) => {
  await page.goto('/login')
  await page.getByRole('link', { name: /forgot password/i }).click()
  await expect(page).toHaveURL(/forgot-password/)
})
