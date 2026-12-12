import { expect, test } from '@playwright/test'

const API_BASE = (process.env.VITE_API_BASE_URL || 'http://localhost:8000/api').replace(/\/$/, '')

test.describe('Phase 4 demo guard, cookie reload, and queue hotkeys', () => {
  test.setTimeout(90_000)

  test('demo admin cannot send invitations and sees the shared demo notice', async ({ page }) => {
    await page.goto('/login')
    await page.getByRole('button', { name: 'Demo' }).click()
    await page.waitForURL('**/app/dashboard', { timeout: 15_000 })

    await page.goto('/app/settings/members')
    await expect(page.getByTestId('member-management-page')).toBeVisible({ timeout: 10_000 })

    await page.getByLabel(/Work email/i).fill('new-teammate@example.com')
    await page.getByRole('button', { name: /Send invitation/i }).click()

    await expect(page.getByText(/shared demo/i).first()).toBeVisible({ timeout: 10_000 })
  })

  test('demo login restores session from HttpOnly cookie across reload', async ({ page }, testInfo) => {
    // Use localhost so the frontend and http://localhost:8000 API are same-site for SameSite=Lax cookies.
    const base = new URL(testInfo.project.use.baseURL || 'http://localhost:5173')
    if (base.hostname === '127.0.0.1') base.hostname = 'localhost'

    await page.goto(new URL('/login', base).toString())
    await page.getByRole('button', { name: 'Demo' }).click()
    await page.waitForURL('**/app/dashboard', { timeout: 15_000 })

    if (process.env.PLAYWRIGHT_PREVIEW) {
      const storedToken = await page.evaluate(() => localStorage.getItem('brandcourt-token'))
      expect(storedToken).toBeNull()
    } else {
      // Clear any dev-mode access token from storage so reload must restore solely via the HttpOnly cookie.
      await page.evaluate(() => localStorage.removeItem('brandcourt-token'))
    }
    await page.reload()

    await expect(page).toHaveURL(/\/app\/dashboard/, { timeout: 15_000 })
    await expect(page.getByRole('heading', { name: 'Insights dashboard' })).toBeVisible({ timeout: 15_000 })
  })

  test('reviewer queue J and K hotkeys move focus between rows', async ({ page, request }) => {
    const unique = `${Date.now()}-${Math.floor(Math.random() * 10000)}`
    const email = `queue-hotkeys-${unique}@example.com`
    const password = 'HotkeyQueue#2026!'
    const reg = await request.post(`${API_BASE}/auth/register-workspace`, {
      data: {
        workspace_name: `Hotkey Queue ${unique}`,
        full_name: 'Queue Reviewer',
        email,
        password,
      },
    })
    expect(reg.ok()).toBeTruthy()
    const { access_token: token } = await reg.json()

    for (const [title, caption] of [
      ['Queue Hotkey Item 1', 'GlowSerum cures acne in 7 days!'],
      ['Queue Hotkey Item 2', "GlowSerum is India's #1 serum!"],
    ]) {
      const created = await request.post(`${API_BASE}/content`, {
        headers: { Authorization: `Bearer ${token}` },
        data: { title, channel: 'instagram', caption },
      })
      expect(created.status()).toBe(201)
      const item = await created.json()

      const analyze = await request.post(`${API_BASE}/content/${item.id}/analyze`, {
        headers: { Authorization: `Bearer ${token}` },
      })
      expect(analyze.status()).toBe(202)
      const { job_id: jobId } = await analyze.json()

      for (let i = 0; i < 30; i += 1) {
        const jobRes = await request.get(`${API_BASE}/jobs/${jobId}`, {
          headers: { Authorization: `Bearer ${token}` },
        })
        const job = await jobRes.json()
        if (job.status === 'completed') break
        await page.waitForTimeout(300)
      }

      const submitRes = await request.post(`${API_BASE}/content/${item.id}/workflow`, {
        headers: { Authorization: `Bearer ${token}` },
        data: { action: 'submit' },
      })
      expect(submitRes.ok()).toBeTruthy()
    }

    await page.goto('/login')
    await page.getByLabel(/Work email/i).fill(email)
    await page.getByLabel(/Password/i).first().fill(password)
    await page.getByRole('button', { name: /^Sign in$/i }).click()
    await page.waitForURL('**/app/dashboard', { timeout: 15_000 })

    await page.goto('/app/reviewer/queue')
    await expect(page.getByTestId('reviewer-queue-page')).toBeVisible({ timeout: 10_000 })

    const rows = page.locator('[data-testid="reviewer-queue-page"] tbody tr[role="button"]')
    await expect(rows.nth(1)).toBeVisible({ timeout: 10_000 })

    await page.keyboard.press('j')
    await expect(rows.nth(0)).toBeFocused()

    await page.keyboard.press('j')
    await expect(rows.nth(1)).toBeFocused()

    await page.keyboard.press('k')
    await expect(rows.nth(0)).toBeFocused()
  })
})
