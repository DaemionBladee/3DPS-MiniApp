/* global document */
import assert from 'node:assert/strict'
import path from 'node:path'
import { expect } from '@playwright/test'

const button = (page, name) => page.getByRole('button', { name, exact: true })
export async function runOrderIntegration({ page, ownerPage, customer, origin, frontend }) {
  async function checkLayout(target, name) {
    for (const width of [320, 375, 412, 768, 1366]) {
      await target.setViewportSize({ width, height: width === 320 ? 640 : 852 })
      assert(
        await target.evaluate(() => {
          const dialog = document.querySelector('dialog[open]')
          return (
            document.documentElement.scrollWidth <= document.documentElement.clientWidth &&
            (!dialog || dialog.scrollWidth <= dialog.clientWidth)
          )
        }),
        'Order overflow at ' + width,
      )
      if (width === 375 || width === 1366)
        await target.screenshot({ path: path.join(frontend, 'test-results', `m09-${name}-${width}.png`) })
    }
  }
  const rid = page.url().split('/').at(-1)
  assert.equal((await customer.request.get(`${origin}/api/v1/owner/orders/${rid}`)).status(), 403)
  await ownerPage.getByRole('link', { name: 'Orders', exact: true }).click()
  await button(ownerPage, 'Bank details').click()
  const settings = ownerPage.getByRole('dialog')
  await settings.getByLabel('Bank name').fill('Demo Bank')
  await settings.getByLabel('Account holder').fill('3DPS Test Workshop')
  await settings.getByLabel('Account number').fill('00123456789')
  await button(settings, 'Save bank details').click()
  await expect(ownerPage.getByText('Bank details saved')).toBeVisible()
  await button(page, 'Refresh order').click()
  await button(page, 'View bank details').click()
  await button(page.getByRole('dialog'), 'Confirm').click()
  await expect(page.getByText('00123456789')).toBeVisible()
  await checkLayout(page, 'customer')
  await attachScreenshot(page, 'DEMO-8123')
  await checkLayout(page, 'screenshot')
  await button(page.getByRole('dialog'), 'Send for review').click()
  await expect(page.getByText('Under review', { exact: true })).toBeVisible()
  await expect(page.getByText('Open design workspace')).toHaveCount(0)
  await button(ownerPage, 'Refresh orders').click()
  await ownerPage.locator('.order-row').filter({ hasText: 'Desktop mounting bracket' }).first().click()
  await expect(button(ownerPage, 'Verify transfer')).toBeVisible()
  await checkLayout(ownerPage, 'owner')
  await button(ownerPage, 'Verify transfer').click()
  const dialog = ownerPage.getByRole('dialog')
  await expect(dialog.getByAltText('Transfer screenshot')).toBeVisible()
  await dialog.getByLabel('Settled amount in MMK').fill('110')
  await dialog.getByLabel('Transfer reference').fill('DEMO-8123')
  await dialog.getByLabel('Internal verification note').fill('Checked the test bank statement.')
  await checkLayout(ownerPage, 'verification')
  await button(dialog, 'Confirm payment').click()
  await expect(ownerPage.getByText('Confirmed', { exact: true })).toBeVisible()
  await button(page, 'Refresh order').click()
  await expect(page.getByText('Open design workspace')).toBeVisible()
  await expect(page.getByText('Settlement ID')).toHaveCount(0)
  console.log(
    'PASS M09: bank instructions and required screenshot, owner verification, customer release and responsive order screens.',
  )
}

export async function runPrintCheckout({ page, ownerPage, customer, origin, frontend, id }) {
  await ownerPage.goto(origin + '/owner')
  await button(ownerPage, 'Load pricing workspace').click()
  await button(ownerPage, 'Prepare mock stock and capacity').click()
  await ownerPage.getByLabel('Configuration review reason').fill('Synthetic workshop test schedule')
  const publish = ownerPage.waitForResponse(
    (r) => r.request().method() === 'POST' && r.url().endsWith('/availability-fixtures'),
  )
  await button(ownerPage, 'Publish simulation availability version').click()
  assert.equal((await publish).status(), 201)
  await ownerPage.goto(origin + '/owner/requests/' + id)
  const calculate = ownerPage.waitForResponse(
    (r) => r.request().method() === 'POST' && r.url().endsWith('/estimates'),
  )
  await button(ownerPage, 'Calculate test estimate').click()
  assert.equal((await calculate).status(), 201)
  await ownerPage.goto(origin + '/owner/quotations/' + id)
  await button(ownerPage, 'Approve & draft').click()
  await button(ownerPage, 'Publish quotation').click()
  await button(ownerPage, 'Confirm publication').click()
  await expect(ownerPage.getByText('Quotation published')).toBeVisible()
  await page.goto(origin + '/app/quotations/' + id)
  await button(page, 'Accept quotation').click()
  await button(page, 'Confirm acceptance').click()
  await page.getByRole('link', { name: 'View order' }).click()
  await page.setViewportSize({ width: 375, height: 812 })
  const confirm = async (target) => button(target.getByRole('dialog'), 'Confirm').click()
  await button(page, 'Reserve stock & capacity').click()
  await confirm(page)
  await attachScreenshot(page, 'DEMO-8097')
  await page.screenshot({ path: path.join(frontend, 'test-results/m09-transfer-375.png') })
  await button(page.getByRole('dialog'), 'Send for review').click()
  await expect(page.getByText('Under review', { exact: true })).toBeVisible()
  const order = await (await customer.request.get(origin + '/api/v1/orders/' + id)).json()
  assert.equal(order.currency, 'MMK')
  assert.equal(order.payment, 'under_review')
  assert.equal(order.credited_at, null)
  await ownerPage.goto(origin + '/owner/orders/' + id)
  await ownerPage.setViewportSize({ width: 375, height: 812 })
  await button(ownerPage, 'Verify transfer').click()
  await ownerPage.getByLabel('Transfer reference').fill('demo 8097')
  await ownerPage.getByLabel('Settled amount in MMK').fill(order.amount.split('.')[0])
  await ownerPage.getByLabel('Internal verification note').fill('Matched the synthetic transfer.')
  await ownerPage.screenshot({ path: path.join(frontend, 'test-results/m09-verify-print-375.png') })
  await button(ownerPage.getByRole('dialog'), 'Confirm payment').click()
  await expect(ownerPage.getByText('Confirmed', { exact: true })).toBeVisible()
  await button(page, 'Refresh order').click()
  await expect(page.getByText('Reserved', { exact: true })).toBeVisible()
  await expect(page.getByText('Matched the synthetic transfer.')).toHaveCount(0)
  console.log(
    'PASS M09 physical: separate MMK order, mock stock and time, transfer evidence and owner verification.',
  )
}

async function attachScreenshot(page, reference) {
  const sample = await page.context().newPage()
  const amount = await page.locator('.order-total').textContent()
  await sample.setContent(
    `<main style="width:320px;padding:22px;background:#eef2ff;font:18px sans-serif;color:#152953"><small>TEST ONLY · SIMULATED TRANSFER</small><h2>${amount}</h2>3DPS Test Workshop<p>Demo Bank · 00123456789</p><strong>${reference}</strong></main>`,
  )
  const buffer = await sample.locator('main').screenshot()
  await sample.close()
  await button(page, 'Upload screenshot').click()
  const dialog = page.getByRole('dialog')
  await expect(button(dialog, 'Send for review')).toBeDisabled()
  await dialog
    .locator('input[type=file]')
    .setInputFiles({ buffer, name: 'test-proof.png', mimeType: 'image/png' })
  await expect(dialog.getByAltText('Transfer screenshot')).toBeVisible()
}
