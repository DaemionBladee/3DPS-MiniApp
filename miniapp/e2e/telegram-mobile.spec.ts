import { expect, test, type Page } from '@playwright/test'
import type {} from '../src/integrations/telegram/types'
import { catalog, CUSTOMER_ID, intakeData, REQUEST_ID } from '../src/features/printing/test-fixtures'

const origin = 'http://127.0.0.1:4173'
const draft = origin + '/app/requests/' + REQUEST_ID

async function launch(page: Page, platform: string) {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.route('https://telegram.org/**', (route) =>
    route.fulfill({ contentType: 'application/javascript', body: '' }),
  )
  await page.addInitScript((platform) => {
    localStorage.setItem('3dps.language', 'en')
    window.Telegram = {
      WebApp: {
        platform,
        initData: 'presentation-fixture',
        colorScheme: 'light',
        viewportStableHeight: 844,
        ready() {},
        expand() {},
        onEvent() {},
        offEvent() {},
        BackButton: {
          show() {},
          hide() {},
          onClick(handler) {
            window.addEventListener('test-back', handler)
          },
          offClick(handler) {
            window.removeEventListener('test-back', handler)
          },
        },
        HapticFeedback: {
          selectionChanged() {
            document.body.dataset.pulse = 'yes'
          },
        },
      },
    }
  }, platform)
  const data = intakeData()
  await page.route('**/api/v1/**', (route) => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/auth/me'))
      return route.fulfill({
        json: {
          user: { id: CUSTOMER_ID, display_name: 'Test', role: 'customer', telegram_id: '11' },
          capabilities: ['auth.read_self'],
          csrf_token: 'fixture',
          environment: 'simulation',
        },
      })
    if (url.pathname.endsWith('/catalog/printing-options'))
      return route.fulfill({
        json: {
          ...catalog,
          materials: [
            ...catalog.materials,
            { key: 'dev-petg', label: 'PETG (development)', color_keys: ['dev-black'] },
          ],
          colors: [...catalog.colors, { key: 'dev-black', label: 'Black (development)' }],
        },
      })
    if (url.pathname.endsWith('/intake')) return route.fulfill({ json: data })
    if (route.request().method() === 'PATCH') {
      data.items[0]!.specification = route.request().postDataJSON().specification
      data.request.version++
      return route.fulfill({ json: data })
    }
    return route.abort()
  })
}

test('Android sheets follow the catalog and native Back respects the active step and pending save', async ({
  page,
}) => {
  await launch(page, 'android')
  await page.goto(draft)
  const steps = page.locator('.print-steps button')
  await expect(steps.last()).toBeInViewport({ ratio: 1 })
  const main = await page.locator('#main-content').boundingBox()
  const bar = await page.locator('.print-bottom-bar').boundingBox()
  expect(main!.y + main!.height).toBeLessThanOrEqual(bar!.y + 1)
  await steps.nth(1).click()
  await expect(page.locator('body')).toHaveAttribute('data-pulse', 'yes')
  const material = page.locator('[id^="material-"]')
  const color = page.locator('[id^="color-"]')
  const dialog = page.getByRole('dialog')
  const back = () =>
    page.evaluate(() => {
      window.dispatchEvent(new Event('test-back'))
    })
  await material.click()
  await expect(dialog.getByRole('button', { pressed: true })).toContainText('PLA')
  await back()
  await expect(dialog).toHaveCount(0)
  await expect(material).toBeFocused()
  await material.click()
  const saved = page.waitForRequest((request) => request.method() === 'PATCH')
  await dialog.getByRole('button', { name: /PETG/ }).click()
  await back()
  await expect(steps.nth(1)).toHaveAttribute('aria-current', 'step')
  expect((await saved).postDataJSON().specification).toMatchObject({
    material_key: 'dev-petg',
    color_key: null,
  })
  await expect(steps.first()).toBeEnabled()
  await color.click()
  await expect(dialog.locator('.filament-swatch')).toHaveCount(1)
  await expect(dialog.getByText(/White/)).toHaveCount(0)
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Increase quantity' }).click()
  await expect(page.getByLabel('Quantity', { exact: true })).toHaveValue('2')
  await expect(steps.first()).toBeEnabled()
  await back()
  await expect(steps.first()).toHaveAttribute('aria-current', 'step')
})

test('iOS preserves draft notes and keeps the focused field visible above the keyboard', async ({ page }) => {
  await launch(page, 'ios')
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto(origin + '/app/requests/new')
  const notes = page.getByRole('textbox')
  await notes.fill('အဖြူ')
  await page.setViewportSize({ width: 390, height: 430 })
  await expect(page.locator('html')).toHaveAttribute('data-keyboard', '')
  await expect(notes).toBeInViewport({ ratio: 1 })
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(page.locator('.primary-nav')).toBeVisible()
  await page.locator('.language-picker select').selectOption('my')
  await expect(notes).toHaveValue('အဖြူ')
  await page.locator('.primary-nav a').first().click()
  await expect(page.locator('.service')).toHaveCount(3)
  await expect(page.locator('body')).not.toHaveAttribute('data-pulse', 'yes')
})

test('narrow Telegram Desktop keeps native selectors and the existing Studio controls', async ({ page }) => {
  await launch(page, 'tdesktop')
  await page.goto(draft)
  await page.locator('.print-steps button').nth(1).click()
  await expect(page.getByLabel('Material', { exact: true })).toHaveValue('dev-pla')
  await expect(page.locator('.choice-trigger,.quantity-stepper')).toHaveCount(0)
  await expect(page.locator('body')).not.toHaveAttribute('data-pulse', 'yes')
})
