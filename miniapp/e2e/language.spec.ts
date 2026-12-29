import { expect, test } from '@playwright/test'

test.beforeEach(async ({ page }) => {
  await page.route('https://telegram.org/**', (route) =>
    route.fulfill({ contentType: 'application/javascript', body: '' }),
  )
  await page.route('**/api/v1/auth/me', (route) => route.fulfill({ status: 401, json: {} }))
})

test('Burmese is first, changing language keeps form values and survives reopening', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 })
  await page.goto('http://127.0.0.1:5173/app')
  const picker = page.getByRole('combobox', { name: /Language/ })
  await expect(picker).toHaveValue('my')
  await expect(page.locator('html')).toHaveAttribute('lang', 'my')
  await page.getByRole('link', { name: /3D ပုံနှိပ်ခြင်း/ }).click()
  const notes = page.getByRole('textbox')
  await notes.fill('Draft • အနီရောင်')
  await picker.selectOption('en')
  await expect(page.getByRole('heading', { name: 'Start a printing request' })).toBeVisible()
  await expect(notes).toHaveValue('Draft • အနီရောင်')
  await expect(page.locator('html')).toHaveAttribute('lang', 'en')
  await page.reload()
  await expect(picker).toHaveValue('en')
  await page.goto('http://127.0.0.1:5173/app/requests/design?service=combined')
  await picker.selectOption('my')
  await expect(page.locator('#design-service')).toHaveValue('design_and_print')
  await expect(page.getByRole('heading', { name: 'ဒီဇိုင်း အပ်မည်' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'ဒီဇိုင်းမူကြမ်း ဖန်တီးမည်' })).toBeDisabled()
  expect(await page.evaluate(() => Object.entries(localStorage))).toEqual([['3dps.language', 'my']])
})

test('production sign-in gate can change language with storage blocked', async ({ page }) => {
  await page.addInitScript(() =>
    Object.defineProperty(window, 'localStorage', {
      get() {
        throw new Error('disabled')
      },
    }),
  )
  await page.goto('http://127.0.0.1:4173/owner')
  await expect(page.getByRole('heading', { name: 'Telegram မှ ဖွင့်ပါ' })).toBeVisible()
  await page.locator('.language-picker select').selectOption('en')
  await expect(page.getByRole('heading', { name: 'Open in Telegram' })).toBeVisible()
})

for (const role of ['owner', 'customer']) {
  test('authenticated Burmese ' + role + ' navigation fits narrow WebViews', async ({ page }) => {
    await page.route('**/api/v1/auth/me', (route) =>
      route.fulfill({
        json: {
          user: {
            id: '00000000-0000-4000-8000-000000000001',
            telegram_id: '11',
            display_name: 'My account',
            role,
          },
          capabilities: ['auth.read_self', 'auth.logout'],
          csrf_token: 'fixture',
          environment: 'simulation',
        },
      }),
    )
    await page.route('**/api/v1/owner/inventory**', (route) => route.fulfill({ json: { low_variants: 0 } }))
    await page.setViewportSize({ width: 320, height: 750 })
    await page.goto('http://127.0.0.1:4173/app')
    await expect(
      page.getByRole('heading', { name: role === 'owner' ? 'အလုပ်ရုံ အခြေအနေ' : 'ဝန်ဆောင်မှုများ' }),
    ).toBeVisible()
    await expect(page.getByRole('button', { name: 'ထွက်မည်', exact: true })).toHaveCount(0)
    await expect(page.locator('.account button')).toHaveCount(0)
    await page.evaluate(() => document.fonts.ready)
    for (const width of [320, 390, 768, 900, 1024, 1280]) {
      await page.setViewportSize({ width, height: 800 })
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
        'width ' + width,
      ).toBeLessThanOrEqual(width)
    }
    await page.locator('.language-picker select').selectOption('en')
    await expect(page.getByRole('button', { name: 'Sign out' })).toHaveCount(0)
    await expect(
      page.getByRole('heading', { name: role === 'owner' ? /Your workshop/ : 'Services' }),
    ).toBeVisible()
  })
}
