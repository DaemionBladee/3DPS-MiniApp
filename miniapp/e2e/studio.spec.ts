import { expect, test } from '@playwright/test'

test('Studio uses local type and keeps service actions in reach in both themes', async ({ page }) => {
  await page.route('https://telegram.org/**', (route) =>
    route.fulfill({ contentType: 'application/javascript', body: '' }),
  )
  await page.setViewportSize({ width: 375, height: 800 })
  await page.goto('http://127.0.0.1:5173/app')
  const heading = page.locator('#customer-title')
  await expect(heading).toBeVisible()
  const picker = page.locator('.language-picker select')
  for (const lang of ['my', 'en']) {
    await picker.selectOption(lang)
    await expect(page.locator('html')).toHaveAttribute('lang', lang)
    const face = lang === 'en' ? 'Hedvig Letters Serif' : 'Myanmar'
    expect(
      await heading.evaluate(async (node, family) => {
        await document.fonts.ready
        return [...document.fonts].some((font) => font.family.includes(family) && font.status === 'loaded')
      }, face),
    ).toBe(true)
    for (const [width, height] of [
      [360, 740],
      [412, 820],
      [768, 1024],
      [1280, 800],
    ] as const) {
      await page.setViewportSize({ width, height })
      await expect(page.locator('.service').last()).toBeInViewport({ ratio: 1 })
      expect(
        await page
          .locator('.service')
          .evaluateAll((links) =>
            links.every(
              (link) => link.getBoundingClientRect().height >= 44 && link.scrollWidth <= link.clientWidth,
            ),
          ),
      ).toBe(true)
    }
    await page.locator('.preview-controls button').click()
    await expect(page.locator('html')).toHaveAttribute('data-theme', lang === 'my' ? 'dark' : 'light')
  }
})
