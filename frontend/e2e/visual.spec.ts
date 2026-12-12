import { expect, test } from '@playwright/test'

/**
 * Visual regression screenshots. They only run when VISUAL=1 so the normal suite stays fast.
 * First run: `VISUAL=1 npx playwright test e2e/visual.spec.ts --update-snapshots` and commit the images.
 * Later runs compare against them and fail on unexpected visual changes.
 */
test.skip(!process.env.VISUAL, 'Set VISUAL=1 to run visual regression tests.')

const PUBLIC_PAGES = ['/', '/login', '/forgot-password', '/privacy']

for (const theme of ['light', 'dark'] as const) {
  for (const path of PUBLIC_PAGES) {
    test(`public ${path} (${theme})`, async ({ page }) => {
      await page.addInitScript((value) => localStorage.setItem('brandcourt-theme', value), theme)
      await page.setViewportSize({ width: 1280, height: 800 })
      await page.goto(path)
      await page.waitForLoadState('networkidle')
      await expect(page).toHaveScreenshot(`${path.replace(/\W+/g, '_') || 'home'}-${theme}.png`, {
        fullPage: true,
        animations: 'disabled',
        maxDiffPixelRatio: 0.02,
      })
    })
  }
}

test('demo dashboard shows onboarding or insights', async ({ page }) => {
  await page.goto('/login')
  await page.getByRole('button', { name: /demo/i }).click()
  await page.waitForURL('**/app/**')
  await page.waitForLoadState('networkidle')
  await expect(page).toHaveScreenshot('demo-dashboard.png', { animations: 'disabled', maxDiffPixelRatio: 0.03 })
})
