/* global document */
import path from 'node:path'
import assert from 'node:assert/strict'
import { expect } from '@playwright/test'
const button = (page, name) => page.getByRole('button', { name, exact: true })
export async function layouts(page, frontend, name, milestone = 'm11') {
  for (const width of [320, 375, 412, 768, 1366]) {
    await page.setViewportSize({ width, height: width === 320 ? 640 : 852 })
    const overflow = await page.evaluate(() =>
      Array.from(
        document.querySelectorAll(
          'html,.sc-sheet[open],.sc-panel,.sc-slot,.sc-tabs,.sc-fields,.work-tracker,.work-numbers,.desk,.desk-panel,.desk-row,.desk-tabs,.desk-compose',
        ),
      )
        .filter((el) => el.scrollWidth > el.clientWidth + 1)
        .map((el) => el.className),
    )
    if (width === 375 || width === 1366 || overflow.length)
      await page.screenshot({
        path: path.join(frontend, 'test-results/' + milestone + '-' + name + '-' + width + '.png'),
      })
    assert.deepEqual(overflow, [], name + ' overflow at ' + width)
  }
}
export async function setupShift({ ownerPage, origin, frontend }) {
  await ownerPage.goto(origin + '/owner')
  await ownerPage.getByRole('link', { name: /Print schedule/ }).click()
  await ownerPage.getByRole('link', { name: 'Printers', exact: true }).click()
  await button(ownerPage, 'Add printer').click()
  const dialog = ownerPage.getByRole('dialog')
  await dialog.getByLabel('Printer name').fill('Studio 01')
  await dialog.getByLabel('Decision note').fill('Workshop simulation shift')
  await layouts(ownerPage, frontend, 'shift')
  await button(dialog, 'Add printer').click()
  await expect(ownerPage.getByText('Virtual printer added.')).toBeVisible()
  await layouts(ownerPage, frontend, 'printers')
}
export async function scheduleOrder({ ownerPage, page, origin, frontend }) {
  await expect(page.getByText('Awaiting assignment', { exact: true })).toBeVisible()
  await ownerPage.getByRole('link', { name: 'Review assignment', exact: true }).click()
  await expect(button(ownerPage, 'Approve schedule')).toBeEnabled()
  await layouts(ownerPage, frontend, 'proposal')
  await button(ownerPage, 'Approve schedule').click()
  const dialog = ownerPage.getByRole('dialog')
  await dialog.getByLabel('Decision note').fill('Checked planned time and profile')
  await layouts(ownerPage, frontend, 'approval')
  await button(dialog, 'Confirm schedule').click()
  await expect(ownerPage.getByText('Assignment history', { exact: true })).toBeVisible()
  await button(page, 'Refresh order').click()
  await expect(page.getByText('Queued · simulation', { exact: true })).toBeVisible()
  await expect(page.getByText(/Studio 01|Checked planned time and profile/)).toHaveCount(0)
  await page.getByText('Queued · simulation', { exact: true }).scrollIntoViewIfNeeded()
  await layouts(page, frontend, 'customer')
  await ownerPage.goto(origin + '/owner/production')
  await expect(ownerPage.locator('.sc-row')).toHaveCount(1)
  await layouts(ownerPage, frontend, 'queue')
  await ownerPage.getByRole('link', { name: 'Calendar', exact: true }).click()
  await expect(ownerPage.locator('.sc-slot')).toContainText('Studio 01')
  await layouts(ownerPage, frontend, 'calendar')
  await ownerPage.locator('.sc-row').click()
  const later = await ownerPage.evaluate(() => {
    const stamp = new Date(Date.now() + 2 * 3600000)
    return new Date(stamp.getTime() - stamp.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
  })
  await ownerPage.getByLabel('Start no earlier than').fill(later)
  await button(ownerPage, 'Review reassignment').click()
  await dialog.getByLabel('Decision note').fill('Move to a later shift')
  await button(dialog, 'Confirm change').click()
  await expect(ownerPage.locator('.sc-log')).toHaveCount(2)
  await expect(ownerPage.locator('.sc-log').last()).toContainText('superseded')
  await ownerPage.locator('.sc-log').last().scrollIntoViewIfNeeded()
  await layouts(ownerPage, frontend, 'history')
  await button(page, 'Refresh order').click()
  await expect(page.getByText(/Move to a later shift/)).toHaveCount(0)
  console.log('PASS M11 shift, calendar, owner approval and private customer schedule across five widths.')
}
