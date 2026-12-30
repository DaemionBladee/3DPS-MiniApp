import { expect, test, type Page } from '@playwright/test'

async function fit(page: Page) {
  await page.evaluate(() => document.fonts.ready)
  await expect
    .poll(() =>
      page.locator('main').evaluate((main) => {
        const doc = document.documentElement
        const nav = document.querySelector('nav')!.getBoundingClientRect()
        return Math.max(
          doc.scrollHeight - innerHeight,
          doc.scrollWidth - innerWidth,
          main.scrollHeight - main.clientHeight,
          main.scrollWidth - main.clientWidth,
          main.scrollTop,
          main.getBoundingClientRect().bottom - nav.top,
        )
      }),
    )
    .toBeLessThanOrEqual(1)
}

for (const role of ['owner', 'customer']) {
  for (const [width, height] of [
    [320, 568],
    [390, 844],
  ] as const) {
    test(`${role} primary tabs fit without scrolling at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height })
      await page.emulateMedia({ reducedMotion: 'reduce' })
      const home = role === 'customer' ? '/app' : '/owner'
      const drafts: string[] = []
      await page.route('https://telegram.org/**', (route) =>
        route.fulfill({ contentType: 'application/javascript', body: '' }),
      )
      await page.route('**/api/v1/**', (route) => {
        const url = new URL(route.request().url())
        const limit = Number(url.searchParams.get('limit'))
        const offset = Number(url.searchParams.get('offset'))
        const items = Array.from({ length: limit }, (_, index) => ({
          title: 'Stand ' + (offset + index + 1),
          stage: 'printing',
          customer: 'Rin',
          order_id: 'order-' + index,
          updated_at: '2026-01-01T10:00:00Z',
          amount: '15500',
          currency: 'MMK',
          status: 'awaiting_payment',
        }))
        if (url.pathname.endsWith('/auth/me'))
          return route.fulfill({
            json: {
              user: {
                id: '00000000-0000-4000-8000-000000000001',
                telegram_id: '11',
                display_name: 'Test',
                role,
              },
              capabilities: ['auth.read_self', 'auth.logout'],
              csrf_token: 'fixture',
              environment: 'simulation',
            },
          })
        if (url.pathname.endsWith('/inventory'))
          return route.fulfill({
            json: {
              rows: items.map((_, i) => ({
                id: String(i),
                material: 'PLA',
                label: 'Spool',
                brand: 'Test',
                location: 'A1',
                diameter_mm: '1.75',
                variant_free: '50',
                minimum_g: '10',
                on_hand: '55',
                reserved: '5',
              })),
              total: 22,
              spool_count: 22,
              low_variants: 1,
              on_hand: '550',
              reserved: '10',
            },
          })
        if (url.pathname.endsWith('/quotations'))
          return route.fulfill({
            json: {
              items: items.map((row) => ({
                ...row,
                request_id: row.order_id,
                status: 'pending_review',
                version: 1,
                submitted_at: row.updated_at,
                total: row.amount,
                currency_code: row.currency,
              })),
              counts: { pending_review: 22, issued: 5, accepted: 2 },
              more: true,
            },
          })
        if (url.pathname.endsWith('/orders')) return route.fulfill({ json: { items, more: true } })
        if (url.pathname.endsWith('/requests')) {
          drafts.push(url.pathname)
          return route.fulfill({ json: { items: [], next_offset: null } })
        }
        return route.abort()
      })
      await page.goto('http://127.0.0.1:4173' + home)
      const nav = page.getByRole('navigation')
      const environmentStatus =
        /\blive\b|simulat(?:ion|ed)|စမ်းသပ်ရန်သာ|စမ်းသပ်ဆဲ|စမ်းသပ်မှု|လက်တွေ့လုပ်ငန်း/i
      for (const language of ['my', 'en']) {
        await page.locator('.language-picker select').selectOption(language)
        const tabs: [string, string][] = [
          ['', role === 'owner' ? '.stock-warning' : '.service-grid'],
          ['#projects', '.workspace-tile'],
          ['/quotations', '.q-row'],
          ['/orders', '.order-row'],
        ]
        if (role === 'owner') tabs.push(['/inventory', '.stock-row'])
        for (const [suffix, selector] of tabs) {
          const tab = nav.locator(`a[href="${home + suffix}"]`)
          await tab.click()
          await expect(tab).toHaveAttribute('aria-current', 'page')
          await expect(page.locator(selector).first()).toBeVisible()
          await expect(page.locator('main')).not.toContainText(environmentStatus)
          await fit(page)
          if (role === 'customer' && !suffix) {
            const banner = page.locator('main .hero')
            await expect(banner.getByRole('heading')).toBeVisible()
            await expect(banner.locator('.hero-art')).toBeVisible()
            await expect(banner.locator('p, .mode, button, a')).toHaveCount(0)
            const homeView = page.locator('main .services')
            await expect(homeView.getByRole('link')).toHaveCount(3)
            await expect(homeView.locator('p, .mode, button')).toHaveCount(0)
          }
          if (suffix === '/quotations' && width === 390) {
            const strip = page.locator('.q-tabs')
            const last = strip.getByRole('button').last()
            const compact = page.locator('.q-status-filter')
            await expect(compact).toBeHidden()
            await expect(last).not.toBeInViewport()
            await page.locator('.q-row').first().focus()
            await page.keyboard.press('Shift+Tab')
            await expect(last).toBeFocused()
            await page.keyboard.press('Enter')
            await expect(last).toHaveAttribute('aria-pressed', 'true')
            await expect(last).toBeInViewport({ ratio: 1 })
            await page.setViewportSize({ width, height: 640 })
            await expect(strip).toBeHidden()
            await expect(compact).toHaveValue(role === 'owner' ? 'rejected' : 'expired')
            await compact.selectOption('issued')
            await page.setViewportSize({ width, height })
            const selected = strip.getByRole('button', { pressed: true })
            const label = await compact.locator('option:checked').textContent()
            await expect(selected).toContainText(label!.split(' (')[0]!)
            await expect(selected).toBeInViewport({ ratio: 1 })
            await fit(page)
          }
          if (suffix === '/orders') {
            const count = await page.locator('.order-row').count()
            await page.locator('.payment-queue footer button').last().click()
            await expect(page.locator('.order-row strong').first()).toHaveText('Stand ' + (count + 1))
            await fit(page)
          }
        }
        await page.locator(role === 'owner' ? '.compact-guide' : '.primary-nav button').click()
        const guide = page.getByRole('dialog')
        await expect(guide).toBeVisible()
        await expect(guide).not.toContainText(environmentStatus)
        await page.keyboard.press('Escape')
        if (role === 'customer') {
          for (const service of ['new', 'design', 'design?service=combined']) {
            await nav.locator('a[href="/app"]').click()
            await page.locator(`a[href="/app/requests/${service}"]`).click()
            await expect(page.locator('.start-page button[type="submit"]')).toBeEnabled()
            await expect(page.locator('main')).not.toContainText(environmentStatus)
          }
        }
      }
      expect(drafts).toEqual([])
      await nav.locator('a[href$="#projects"]').click()
      const openDrafts = page.getByRole('button', {
        name: role === 'owner' ? /Customer drafts/ : /Project drafts/,
      })
      await openDrafts.click()
      const dialog = page.getByRole('dialog')
      await expect(dialog.getByText('No drafts here yet')).toBeVisible()
      expect(drafts).toEqual([role === 'owner' ? '/api/v1/owner/requests' : '/api/v1/requests'])
      if (role === 'customer') {
        await dialog.getByText('Quick draft').click()
        await dialog.getByRole('textbox').fill('Test draft')
      }
      await page.keyboard.press('Escape')
      await expect(openDrafts).toBeFocused()
      await fit(page)
      if (role === 'customer') {
        await openDrafts.click()
        await expect(dialog.getByRole('textbox')).toHaveValue('Test draft')
      }
    })
  }
}
