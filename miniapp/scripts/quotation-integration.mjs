/* global document */
import assert from 'node:assert/strict'
import path from 'node:path'
import { expect } from '@playwright/test'

const sizes = [
  [375, 667],
  [393, 852],
  [412, 915],
  [768, 1024],
  [1366, 900],
]
const button = (page, name) => page.getByRole('button', { name, exact: true })
async function fits(page) {
  for (const [width, height] of sizes) {
    await page.setViewportSize({ width, height })
    assert(
      await page.evaluate(() => {
        const dialog = document.querySelector('dialog[open]')
        const root = document.documentElement
        return (
          root.scrollWidth <= root.clientWidth &&
          (!dialog ||
            (dialog.scrollWidth <= dialog.clientWidth &&
              dialog.getBoundingClientRect().bottom <= root.clientHeight + 1))
        )
      }),
      'Quotation overflow at ' + width,
    )
  }
}
export async function runQuotationIntegration({ page, ownerPage, customer, origin, frontend }) {
  async function capture(target, name, width = 393, height = 852) {
    await target.setViewportSize({ width, height })
    await target.evaluate(() => document.fonts.ready)
    await target.screenshot({
      path: path.join(frontend, 'test-results', 'm08-' + name + '.png'),
      fullPage: false,
    })
  }
  await ownerPage.getByRole('link', { name: 'Quotes', exact: true }).click()
  const row = ownerPage.locator('.q-row').filter({ hasText: 'Desktop mounting bracket' }).first()
  await expect(row).toBeVisible()
  await fits(ownerPage)
  await capture(ownerPage, 'desk', 1366, 900)
  await row.click()
  await expect(button(ownerPage, 'Approve & draft')).toBeEnabled()
  await fits(ownerPage)
  await capture(ownerPage, 'review', 1366, 900)
  await button(ownerPage, 'Ask customer').click()
  const dialog = ownerPage.getByRole('dialog')
  await expect(button(dialog, 'Send message')).toBeDisabled()
  await dialog.getByRole('textbox').fill('Please confirm the bracket dimensions.')
  await button(dialog, 'Send message').click()
  await expect(ownerPage.getByText('Clarification requested', { exact: true })).toBeVisible()
  const customerUrl = ownerPage.url().replace('/owner/', '/app/')
  await page.goto(customerUrl)
  await button(page, 'Reply to workshop').click()
  await page.getByRole('dialog').getByRole('textbox').fill('Confirmed, 30 × 20 × 10 mm.')
  await button(page, 'Send message').click()
  await expect(page.getByText('Reply sent', { exact: true })).toBeVisible()
  await button(ownerPage, 'Refresh quotation').click()
  await button(ownerPage, 'Approve & draft').click()
  await button(ownerPage, 'Edit draft').click()
  await fits(ownerPage)
  await ownerPage.getByLabel('Service or fee').fill('Bracket design & two revisions')
  await ownerPage.getByLabel('Customer notes').fill('Includes a preview for your review.')
  await ownerPage.getByLabel(/Internal notes/).fill('Private test memo')
  await button(ownerPage, 'Save draft').click()
  await expect(ownerPage.getByText('Draft saved')).toBeVisible()
  await button(ownerPage, 'Publish quotation').click()
  await fits(ownerPage)
  await capture(ownerPage, 'publication')
  await button(dialog, 'Confirm publication').click()
  await expect(ownerPage.getByText('Quotation published')).toBeVisible()
  const publicResult = await customer.request.get(customerUrl.replace('/app/', '/api/v1/'))
  assert.equal(publicResult.status(), 200)
  assert(!/Private test memo|internal_notes|policy_snapshot|source_snapshot/.test(await publicResult.text()))
  await page.getByRole('link', { name: 'Quotes', exact: true }).click()
  const offer = page.locator('.q-row').filter({ hasText: 'Desktop mounting bracket' }).first()
  await expect(offer).toContainText('110 MMK')
  await fits(page)
  await capture(page, 'inbox')
  await offer.click()
  await expect(page.locator('.q-line')).toContainText('1 × 110 MMK')
  await fits(page)
  await capture(page, 'document', 1366, 900)
  await capture(page, 'mobile')
  await button(page, 'Decline').click()
  await expect(button(page, 'Confirm decline')).toBeVisible()
  await button(page, 'Cancel').click()
  await button(page, 'Ask a question').click()
  await expect(button(page, 'Send message')).toBeDisabled()
  await page.getByRole('dialog').getByRole('textbox').fill('How many revisions are included?')
  await button(page, 'Send message').click()
  await expect(page.locator('.q-status')).toHaveText('Question sent')
  await expect(button(page, 'Accept quotation')).toHaveCount(0)
  await button(ownerPage, 'Refresh quotation').click()
  await button(ownerPage, 'Prepare new version').click()
  await button(ownerPage, 'Edit draft').click()
  await ownerPage.getByLabel('Customer notes').fill('Two revisions are included in the agreed scope.')
  await button(ownerPage, 'Save draft').click()
  await expect(ownerPage.getByText('Draft saved')).toBeVisible()
  await button(ownerPage, 'Publish quotation').click()
  await button(dialog, 'Confirm publication').click()
  await expect(ownerPage.getByText('Quotation published')).toBeVisible()
  await button(page, 'Refresh quotation').click()
  await expect(page.locator('summary').filter({ hasText: 'Version 1' })).toContainText('superseded')
  await button(page, 'Accept quotation').click()
  await expect(page.getByRole('dialog')).toContainText('Test offer, version 2')
  await expect(page.getByRole('dialog')).toContainText('110 MMK')
  await fits(page)
  await capture(page, 'accept', 375, 667)
  await button(page, 'Confirm acceptance').click()
  await expect(page.getByText('Acceptance recorded')).toBeVisible()
  await expect(page.getByRole('link',{name:'View order'})).toBeVisible()
  await expect(button(page, 'Accept quotation')).toHaveCount(0)
  await button(ownerPage, 'Refresh quotation').click()
  await expect(ownerPage.locator('.q-status')).toHaveText('Accepted')
  await ownerPage.getByRole('link', { name: 'Quotes', exact: true }).click()
  await ownerPage.getByLabel('Service stage').selectOption('printing')
  const pending = ownerPage.locator('.q-row').filter({ hasText: '3D print' }).first()
  await pending.click()
  await expect(button(ownerPage, 'Approve & draft')).toBeDisabled()
  await button(ownerPage, 'Reject request').click()
  await expect(button(dialog, 'Confirm rejection')).toBeDisabled()
  await dialog.getByRole('textbox').fill('A printable model is required.')
  await button(dialog, 'Confirm rejection').click()
  await expect(ownerPage.locator('.q-status')).toHaveText('Rejected')
  await page.goto(ownerPage.url().replace('/owner/', '/app/'))
  await expect(page.locator('.q-status')).toHaveText('Rejected')
  await expect(page.getByText('A printable model is required.').first()).toBeVisible()
  assert.equal(new URL(page.url()).origin, origin)
  await page.goto(customerUrl)
  await page.getByRole('link',{name:'View order'}).click()
  console.log(
    'PASS M08: real review, clarification, editing, publication, public projection, confirmation and acceptance across five responsive viewports.',
  )
}
