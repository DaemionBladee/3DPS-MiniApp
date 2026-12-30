import { expect, test } from '@playwright/test'

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('3dps.language', 'en'))
  // Presentation tests need no external Telegram network or bot credentials.
  await page.route('https://telegram.org/**', route => route.fulfill({ contentType: 'application/javascript', body: '' }))
  // Browser auth gates use explicit denial fixtures. Backend proof validation has
  // separate PostgreSQL integration tests; these fixtures grant no real session.
  await page.route('**/api/v1/auth/**', route => route.fulfill({ status: 401, json: { code: 'unauthenticated' } }))
})

for (const viewport of [
  { width: 320, height: 780 },
  { width: 390, height: 844 },
  { width: 768, height: 1024 },
  { width: 1440, height: 1000 },
]) {
  test(`customer/owner navigation and themes at ${viewport.width}px`, async ({ page }) => {
    await page.setViewportSize(viewport)
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    await page.goto('http://127.0.0.1:5173/app')
    await expect(page.getByRole('heading', { name: 'Services' })).toBeVisible()
    await expect(page.getByRole('link', { name: '3D printing', exact: true })).toHaveAttribute('href', '/app/requests/new')
    await expect(page.getByRole('button', { name: 'Start a project' })).toHaveCount(0)
    await expect(page.getByRole('heading', { name: 'Custom design' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
    await expect(page.getByRole('group', { name: 'Preview workspace' })).toHaveCount(0)
    await page.goto('http://127.0.0.1:5173/owner')
    await expect(page).toHaveURL(/\/owner$/)
    await expect(page.getByRole('heading', { name: 'Your workshop, at a glance.' })).toBeVisible()
    expect(await page.locator('.owner-intro > div').evaluate(element => element.getBoundingClientRect().width)).toBeGreaterThan(140)
    await page.getByRole('button', { name: 'Switch to dark theme' }).click()
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
    await page.getByRole('button', { name: 'Switch to light theme' }).click()
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
    await expect(page.getByRole('link', { name: 'My projects' })).toHaveCount(0)
    await page.getByRole('navigation').getByRole('link', {name:'Queues'}).click()
    await expect(page.getByRole('heading', {name: 'Work queues'})).toBeVisible()
    await expect(page.locator('.owner-intro')).toBeHidden()
    for (const name of ['Submitted printing requests', 'Design review workspace', 'Processing queue', 'Customer drafts', 'Pricing settings']) {
      await expect(page.getByRole('heading', { name })).toBeVisible()
    }
    await page.goBack()
    await expect(page).toHaveURL(/\/owner$/)
    await page.goBack()
    await expect(page).toHaveURL(/\/app$/)
    expect(errors).toEqual([])
  })
}

test('connection loading, error and retry states are real transport states', async ({ page }) => {
  let requests = 0
  await page.route('**/api/v1/health', async route => {
    requests += 1
    if (requests === 1) {
      await route.fulfill({ status: 503, contentType: 'text/html', body: '<h1>Unavailable</h1>' })
    } else await route.fulfill({ json: { status: 'ok' } })
  })
  await page.goto('http://127.0.0.1:5173/app')
  // The workspace can still be loading and announce its own status during retry.
  await page.getByRole('button', { name: 'How it works' }).click()
  const connection = page.locator('footer.connection-card')
  await connection.getByRole('button', { name: 'Check connection' }).click()
  await expect(connection.getByRole('alert')).toContainText('Service not connected')
  await connection.getByRole('button', { name: 'Try again' }).click()
  await expect(connection.getByRole('status')).toContainText('Service reachable')
  expect(requests).toBe(2)
})

test('production rejects URL/storage role hints despite mock-enabled build environment', async ({ page }) => {
  const requests: string[] = []
  page.on('request', request => { if (request.url().includes('/api/')) requests.push(request.url()) })
  await page.addInitScript(() => {
    localStorage.setItem('role', 'owner')
    localStorage.setItem('VITE_TELEGRAM_MOCK', 'true')
  })
  await page.goto('http://127.0.0.1:4173/owner?role=owner&mock=true')
  await expect(page.getByRole('heading', { name: 'Open in Telegram' })).toBeVisible()
  await expect(page.getByRole('group', { name: 'Preview workspace' })).toHaveCount(0)
  await expect(page.getByRole('heading', { name: 'Your workshop, at a glance.' })).toHaveCount(0)
  expect(requests).toEqual(['http://127.0.0.1:4173/api/v1/auth/me'])
})

test('production Telegram appearance never grants a verified owner role', async ({ page }) => {
  await page.addInitScript(() => {
    // Synthetic SDK for presentation testing, not a signed/verified Telegram identity.
    Object.assign(window, { Telegram: { WebApp: {
      initData: 'unsigned-test-data', colorScheme: 'dark',
      themeParams: { bg_color: '#112233', text_color: '#ffffff' },
      safeAreaInset: { top: 20, bottom: 10 }, contentSafeAreaInset: { top: 12 },
      ready() {}, expand() {}, onEvent() {}, offEvent() {},
    } } })
  })
  await page.goto('http://127.0.0.1:4173/owner')
  await expect(page.getByRole('heading', { name: 'Sign-in required' })).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  expect(await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--tg-safe-area-inset-top'))).toBe('20px')
  await expect(page.getByRole('group', { name: 'Preview workspace' })).toHaveCount(0)
})

test('local preview supports keyboard navigation and does not silently add future screens', async ({ page }) => {
  await page.goto('http://127.0.0.1:5173/app')
  await page.getByRole('link', { name: '3D printing', exact: true }).focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'Start a printing request' })).toBeVisible()
  await page.goto('http://127.0.0.1:5173/app/orders/new')
  await expect(page.getByRole('heading', { name: 'This idea hasn’t taken shape.' })).toBeVisible()
  await page.getByRole('link', { name: /overview|workspace|home/i }).first().click()
  await expect(page.getByRole('heading', { name: 'Services' })).toBeVisible()
})


const serverSession = (role: 'customer' | 'owner') => ({
  user: { id: '00000000-0000-4000-8000-000000000001', telegram_id: '12345', display_name: 'Server account', role },
  capabilities: role === 'owner' ? ['auth.read_self', 'auth.logout', 'owner.auth_check'] : ['auth.read_self', 'auth.logout'],
  csrf_token: 'fixture-csrf-token', environment: 'simulation',
})

test('production customer cookie response cannot open the Owner workspace', async ({ page }) => {
  await page.route('**/api/v1/auth/me', route => route.fulfill({ json: serverSession('customer') }))
  await page.goto('http://127.0.0.1:4173/owner?role=owner')
  await expect(page).toHaveURL('http://127.0.0.1:4173/app')
  await expect(page.getByRole('heading', { name: 'Your workshop, at a glance.' })).toHaveCount(0)
  await expect(page.getByRole('heading', { name: 'Services' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Owner workspace' })).toHaveCount(0)
})

test('production Owner has no sign-out control and loses access when the session expires', async ({ page }) => {
  await page.route('**/api/v1/owner/inventory**', route => route.fulfill({ json: { low_variants: 0 } }))
  let expired = false
  await page.route('**/api/v1/auth/me', route =>
    expired ? route.fulfill({ status: 401, json: {} }) : route.fulfill({ json: serverSession('owner') }),
  )
  await page.goto('http://127.0.0.1:4173/app')
  await expect(page.getByText('Server account')).toBeVisible()
  await expect(page).toHaveURL('http://127.0.0.1:4173/owner')
  await expect(page.getByRole('link', { name: 'Customer workspace' })).toHaveCount(0)
  await expect(page.getByRole('link', { name: '3D printing', exact: true })).toHaveCount(0)
  await expect(page.getByRole('heading', { name: 'Your workshop, at a glance.' })).toBeVisible()
  await expect(page.getByRole('group', { name: 'Preview workspace' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Sign out' })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Notifications' })).toBeVisible()
  expired = true
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  await expect(page.getByRole('heading', { name: 'Open in Telegram' })).toBeVisible()
  await expect(page.getByText('Server account')).toHaveCount(0)
})

test('mobile service links open the selected forms without accessing private records', async ({ page }) => {
  const requests: string[] = []
  page.on('request', request => { if (new URL(request.url()).pathname.startsWith('/api/')) requests.push(request.url()) })
  await page.setViewportSize({ width: 360, height: 740 })
  await page.goto('http://127.0.0.1:5173/app')
  await page.getByRole('link', { name: 'My projects' }).click()
  await page.getByRole('link', { name: 'Explore services' }).click()
  await page.getByRole('link', { name: 'Custom design', exact: true }).click()
  await expect(page.getByLabel('Design service')).toHaveValue('custom_design')
  await page.getByRole('link', { name: 'Back to studio' }).click()
  await page.getByRole('link', { name: 'Design and Print', exact: true }).click()
  await expect(page.getByLabel('Design service')).toHaveValue('design_and_print')
  await expect(page.getByRole('button', { name: 'Create design draft' })).toBeDisabled()
  await page.getByRole('link', { name: 'Back to studio' }).click()
  await page.getByRole('link', { name: /3D printing/ }).click()
  await expect(page.getByRole('button', { name: 'Create printing draft' })).toBeDisabled()
  await page.getByRole('button', { name: 'How it works' }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  expect(requests).toEqual([])
})

test('production allows the Telegram SDK and blocks inline scripts', async ({ page }) => {
  let sdkLoaded = false
  await page.route('https://telegram.org/js/telegram-web-app.js*', async route => {
    sdkLoaded = true
    await route.fulfill({ contentType: 'application/javascript', body: '' })
  })
  await page.goto('http://127.0.0.1:4173/app')
  await expect(page.getByRole('heading', { name: 'Open in Telegram' })).toBeVisible()
  expect(sdkLoaded).toBe(true)
  const blocked = await page.evaluate(() => {
    const probe = document.createElement('script')
    probe.textContent = "document.documentElement.dataset.inlineScript = 'ran'"
    document.head.appendChild(probe)
    probe.remove()
    return !document.documentElement.hasAttribute('data-inline-script')
  })
  expect(blocked).toBe(true)
})

test('a delayed Telegram SDK never leaves a blank page or restores an unbound cookie', async ({ page }) => {
  let release!: () => void
  const paused = new Promise<void>(resolve => { release = resolve })
  let requests = 0
  page.on('request', request => { if (request.url().includes('/api/')) requests++ })
  await page.route('https://telegram.org/**', async route => {
    await paused
    await route.fulfill({ contentType: 'application/javascript', body: '' })
  })
  await page.goto('http://127.0.0.1:4173/app', {waitUntil: 'commit'})
  await expect(page.locator('#startup-progress')).toBeVisible()
  await expect(page.locator('#startup-reload')).toBeVisible({timeout: 15000})
  expect(requests).toBe(0)
  release()
  await expect(page.getByRole('heading', {name: 'Open in Telegram'})).toBeVisible()
  expect(requests).toBe(1)
})

test('a blocked SDK shows recovery help before any session request', async ({ page }) => {
  let requests = 0
  page.on('request', request => { if (request.url().includes('/api/')) requests++ })
  await page.route('https://telegram.org/**', route => route.abort())
  await page.goto('http://127.0.0.1:4173/app')
  await expect(page.locator('#startup-reload')).toBeVisible()
  expect(requests).toBe(0)
})

test('Android can show the local recovery screen when the SDK is unreachable', async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, 'TelegramWebviewProxy', {
      value: {
        postEvent(name: string, data: string) {
          if (name === 'web_app_ready' && data === '{}') document.documentElement.dataset.androidReady = 'yes'
        },
      },
    })
  })
  let requests = 0
  page.on('request', request => { if (request.url().includes('/api/')) requests++ })
  await page.route('https://telegram.org/**', route => route.abort())
  await page.goto('http://127.0.0.1:4173/app')
  await expect(page.locator('html')).toHaveAttribute('data-android-ready', 'yes')
  await expect(page.locator('#startup-reload')).toBeVisible()
  expect(requests).toBe(0)
})

for (const delayed of [false, true]) {
  test(`Android waits for launch data before checking a cookie (late data: ${delayed})`, async ({page}) => {
    await page.addInitScript(() => {
      Object.defineProperty(window, 'TelegramWebviewProxy', {
        value: { postEvent(name: string, data: string) {
          if (name === 'web_app_ready' && data === '{}') document.documentElement.dataset.androidReady = 'yes'
        } },
      })
    })
    await page.route('https://telegram.org/**', route => route.fulfill({
      contentType: 'application/javascript',
      body: 'window.Telegram = { WebApp: { initData: "", ready(){}, expand(){}, onEvent(){}, offEvent(){} } }',
    }))
    const calls: string[] = []
    await page.route('**/api/v1/auth/**', route => {
      calls.push(new URL(route.request().url()).pathname)
      return route.fulfill({status: 401, json: {code: 'authentication_required'}})
    })
    await page.goto('http://127.0.0.1:4173/app')
    await expect(page.locator('html')).toHaveAttribute('data-android-ready', 'yes')
    expect(calls).toEqual([])
    if (delayed) {
      await page.evaluate(() => {
        const sdk = (window as unknown as { Telegram: { WebApp: { initData: string } } }).Telegram
        sdk.WebApp.initData = 'fixture'
      })
      await expect(page.getByRole('heading', {name: 'Sign-in required'})).toBeVisible()
      expect(calls).toEqual(['/api/v1/auth/me', '/api/v1/auth/telegram'])
    } else {
      await expect(page.locator('#launch-unavailable')).toBeVisible({timeout: 8000})
      await expect(page.locator('#startup-reload')).toBeVisible()
      expect(calls).toEqual([])
    }
  })
}
