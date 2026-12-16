/* global document */
import assert from 'node:assert/strict'
import path from 'node:path'
import { expect } from '@playwright/test'

const button = (page, name) => page.getByRole('button', { name, exact: true })
async function layouts(page, frontend, name) {
  for (const width of [320, 375, 412, 768, 1366]) {
    await page.setViewportSize({ width, height: width === 320 ? 640 : 852 })
    const overflow = await page.evaluate(() =>
      Array.from(document.querySelectorAll('html, dialog[open], .stock-box, .stock-totals, .primary-nav'))
        .filter((el) => el.scrollWidth > el.clientWidth)
        .map((el) => el.className),
    )
    assert.deepEqual(overflow, [], name + ' at ' + width)
    if (width === 375 || width === 1366)
      await page.screenshot({ path: path.join(frontend, 'test-results/m10-' + name + '-' + width + '.png') })
  }
}
async function save(ownerPage, notice) {
  await button(ownerPage, 'Review entry').click()
  await button(ownerPage, 'Confirm entry').click()
  await expect(ownerPage.getByText(notice, { exact: false })).toBeVisible()
  await button(ownerPage, 'Dismiss').click()
}
export async function runInventoryIntegration({ page, ownerPage, origin, frontend }) {
  await expect(page.getByRole('link', { name: 'Stock', exact: true })).toHaveCount(0)
  await ownerPage.getByRole('link', { name: 'Stock', exact: true }).click()
  await expect(ownerPage.getByText('Receive your first spool')).toBeVisible()
  for (const [label, brand, amount] of [
    ['W-01', 'Formline', '1000'],
    ['B-02', 'Polybase', '150'],
  ]) {
    await button(ownerPage, 'Receive spool').click()
    const form = ownerPage.getByRole('dialog')
    await form.getByLabel('Spool label').fill(label)
    await form.getByLabel('Location').fill('Rack A')
    await form.getByLabel('Brand').fill(brand)
    if (label === 'B-02') await form.locator('select[name=color_key]').selectOption('dev-black')
    await form.getByLabel('Net filament (g)').fill(amount)
    await form.getByLabel('Total cost (MMK)').fill('55000')
    await form.getByLabel('Reason').fill('Receipt INV-403')
    if (label === 'W-01') await layouts(ownerPage, frontend, 'receipt')
    await save(ownerPage, 'Spool received')
    await expect(ownerPage.getByText('Receipt INV-403')).toBeVisible()
    if (label === 'W-01') {
      await button(ownerPage, 'Adjust stock').click()
      const dialog = ownerPage.getByRole('dialog')
      await dialog.getByLabel('Measured net weight (g)').fill('984')
      await dialog.getByLabel('Reason').fill('Reweighed after drying')
      await button(dialog, 'Review entry').click()
      await expect(dialog.getByText('-16 g')).toBeVisible()
      await layouts(ownerPage, frontend, 'stocktake')
      await button(dialog, 'Confirm entry').click()
      await expect(ownerPage.getByText('Reweighed after drying')).toBeVisible()
      await button(ownerPage, 'Dismiss').click()
    }
    await ownerPage.getByRole('link', { name: 'Inventory', exact: true }).click()
  }
  await expect(ownerPage.locator('.stock-row')).toHaveCount(2)
  await layouts(ownerPage, frontend, 'inventory')
  const search = ownerPage.getByRole('searchbox', { name: 'Find spools' })
  await search.pressSequentially('Formline', { delay: 50 })
  await expect(search).toBeFocused()
  await expect(ownerPage.locator('.stock-row')).toHaveCount(1)
  await expect(ownerPage.locator('.stock-row')).toContainText('W-01')
  await search.clear()
  await expect(ownerPage.locator('.stock-row')).toHaveCount(2)
  await ownerPage.getByRole('button', { name: /Low stock/ }).click()
  await expect(ownerPage.locator('.stock-row')).toHaveCount(1)
  await ownerPage.goto(origin + '/owner')
  console.log('PASS M10 inventory, stocktake, low-stock filter and responsive owner screens.')
}
export async function runUsageIntegration({ ownerPage, origin, frontend }) {
  await ownerPage.goto(origin + '/owner/inventory')
  await ownerPage.locator('.stock-row').filter({ hasText: 'W-01' }).click()
  await expect(button(ownerPage, 'Record usage')).toBeVisible()
  await layouts(ownerPage, frontend, 'reservations')
  await button(ownerPage, 'Record usage').click()
  const dialog = ownerPage.getByRole('dialog')
  await dialog.getByLabel('Part weight (g)').fill('0.01')
  await dialog.getByLabel('Waste (g)').fill('0.001')
  await dialog.getByLabel('Reason').fill('Measured test part')
  await save(ownerPage, 'Usage recorded')
  await expect(ownerPage.getByText('Includes 0.001 g waste')).toBeVisible()
  console.log('PASS M10 verified item reservation, partial usage and waste.')
}
