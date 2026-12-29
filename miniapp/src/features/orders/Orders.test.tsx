import { QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'
import { createQueryClient } from '../../app/query-client'
import { AuthContext, type AuthContextValue } from '../auth/context'
import Orders from './Orders'
import type { Order } from './workflow'

const fetcher = vi.fn<typeof fetch>()
const order: Order = {
  order_id: 'order-01',
  quotation_id: 'offer-01',
  quote_version: 1,
  project_id: 'project-01',
  version: 3,
  mode: 'simulation',
  customer: 'Rin',
  title: 'Studio stand',
  stage: 'printing',
  status: 'payment_under_review',
  payment: 'under_review',
  category: 'physical_goods',
  currency: 'MMK',
  amount: '15000.00000000',
  server_time: '2026-06-01T10:00:00Z',
  updated_at: '2026-06-01T09:59:00Z',
  due_at: '2026-06-01T11:00:00Z',
  hold: 'held',
  hold_until: '2026-06-01T10:10:00Z',
  bank_configured: true,
  has_receipt: true,
  bank_account: null,
  settlement_reference: null,
  credited_at: null,
  refunded_at: null,
  history: [],
  notes: '',
  lines: [],
  actions: ['verify', 'reject', 'hold'],
}

function mount(owner: boolean, detail = true) {
  const base = owner ? '/owner/orders' : '/app/orders'
  const auth: AuthContextValue = {
    status: 'authenticated',
    session: {
      user: { role: owner ? 'owner' : 'customer', id: 'user', telegram_id: '77', display_name: 'Rin' },
      csrf_token: 'csrf',
      environment: 'simulation',
      capabilities: [],
    },
    error: null,
    isLoggingOut: false,
    logout: vi.fn(),
    refreshSession: vi.fn(),
  }
  const cache = createQueryClient()
  render(
    <QueryClientProvider client={cache}>
      <AuthContext.Provider value={auth}>
        <MemoryRouter initialEntries={[base + (detail ? '/order-01' : '')]}>
          <Routes>
            <Route path={base + '/:orderId?'} element={<Orders owner={owner} />} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>
    </QueryClientProvider>,
  )
  return cache
}

beforeEach(() => {
  fetcher.mockReset()
  Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: vi.fn(() => 'blob:preview') })
  Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: vi.fn() })
  Object.defineProperty(HTMLDialogElement.prototype, 'close', {
    configurable: true,
    value(this: HTMLDialogElement) {
      this.open = false
      this.dispatchEvent(new Event('close'))
    },
  })
  vi.stubGlobal('fetch', fetcher)
  vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  Object.defineProperty(HTMLDialogElement.prototype, 'showModal', {
    configurable: true,
    value(this: HTMLDialogElement) {
      this.open = true
    },
  })
})

it('keeps unverified customer evidence distinct from a settled transfer', async () => {
  fetcher
    .mockResolvedValueOnce(Response.json({ ...order, actions: [] }))
    .mockResolvedValueOnce(new Response('preview', { headers: { 'Content-Type': 'image/jpeg' } }))
  mount(false)
  expect(await screen.findByText(/Screenshot received/)).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Download screenshot' })).toBeNull()
  expect(screen.queryByText('Verify transfer')).toBeNull()
  fireEvent.load(await screen.findByAltText('Transfer screenshot'))
  expect(fetcher.mock.calls[1]?.[0]).toBe('/api/v1/orders/order-01/receipt?version=3')
  fireEvent.click(screen.getByRole('button', { name: 'View payment screenshot' }))
  const viewer = within(screen.getByRole('dialog', { name: 'Payment screenshot' }))
  expect(viewer.getByAltText('Full payment screenshot')).toHaveAttribute('src', 'blob:preview')
  fireEvent.click(viewer.getByRole('button', { name: 'Zoom in' }))
  fireEvent.click(viewer.getByRole('button', { name: 'Fit screenshot' }))
  fireEvent.click(viewer.getByRole('button', { name: 'Close screenshot' }))
  expect(screen.queryByRole('dialog')).toBeNull()
})

it('does not show a replacement screenshot against an outdated order', async () => {
  fetcher
    .mockResolvedValueOnce(Response.json({ ...order, actions: [] }))
    .mockResolvedValueOnce(Response.json({ code: 'order_changed' }, { status: 409 }))
  mount(false)
  expect(await screen.findByRole('alert')).toHaveTextContent('Refresh it to see the current screenshot')
  expect(screen.queryByAltText('Transfer screenshot')).toBeNull()
})

it('keeps confirmation disabled until an unreadable preview is successfully retried', async () => {
  fetcher
    .mockResolvedValueOnce(Response.json(order))
    .mockResolvedValueOnce(new Response('preview', { headers: { 'Content-Type': 'image/jpeg' } }))
    .mockResolvedValueOnce(new Response('preview', { headers: { 'Content-Type': 'image/jpeg' } }))
  mount(true)
  fireEvent.click(await screen.findByText('Verify transfer'))
  const dialog = within(screen.getByRole('dialog'))
  fireEvent.error(await dialog.findByAltText('Transfer screenshot'))
  expect(dialog.getByText('Confirm payment')).toBeDisabled()
  fireEvent.click(dialog.getByText('Retry preview'))
  fireEvent.load(await dialog.findByAltText('Transfer screenshot'))
  expect(dialog.getByText('Confirm payment')).toBeEnabled()
  expect(fetcher.mock.calls[2]?.[0]).toBe('/api/v1/owner/orders/order-01/receipt?version=3')
})

it('requires independent owner input and keeps the form open on a mismatched amount', async () => {
  fetcher
    .mockResolvedValueOnce(Response.json(order))
    .mockResolvedValueOnce(new Response('preview', { headers: { 'Content-Type': 'image/jpeg' } }))
    .mockResolvedValueOnce(Response.json({ code: 'amount_mismatch' }, { status: 409 }))
  mount(true)
  fireEvent.click(await screen.findByText('Verify transfer'))
  expect(screen.getByRole('button', { name: 'Download screenshot' })).toBeVisible()
  const dialog = within(screen.getByRole('dialog'))
  expect(dialog.getByText('Confirm payment')).toBeDisabled()
  fireEvent.load(await dialog.findByAltText('Transfer screenshot'))
  expect(fetcher.mock.calls[1]?.[0]).toBe('/api/v1/owner/orders/order-01/receipt?version=3')
  expect(dialog.getByText('Confirm payment')).toBeEnabled()
  const amount = dialog.getByLabelText('Settled amount in MMK')
  expect(amount).toHaveValue('')
  fireEvent.change(amount, { target: { value: '1000' } })
  fireEvent.change(dialog.getByLabelText('Transfer reference'), { target: { value: 'test-1234' } })
  fireEvent.change(dialog.getByLabelText('Internal verification note'), {
    target: { value: 'Test settlement' },
  })
  fireEvent.click(dialog.getByText('Confirm payment'))
  expect(await dialog.findByRole('alert')).toHaveTextContent('exact full amount')
  const [url, init] = fetcher.mock.calls[2]!
  expect(url).toBe('/api/v1/owner/orders/order-01/verification')
  expect(JSON.parse(String(init?.body))).toEqual({
    action: 'verify',
    version: 3,
    amount: '1000',
    currency: 'MMK',
    reference: 'test-1234',
    reason: 'Test settlement',
  })
  expect(new Headers(init?.headers).get('Idempotency-Key')).toBeTruthy()
  expect(amount).toHaveValue('1000')
})

it('blocks a stale evidence dialog when the server reports an expired reservation', async () => {
  const pending = {
    ...order,
    status: 'awaiting_payment',
    payment: 'unpaid',
    actions: ['submit_evidence'],
    bank_account: {
      bank_name: 'Test Bank',
      account_name: 'Demo Workshop',
      account_number: '00123456789',
      version: 1,
    },
    has_receipt: false,
  }
  fetcher
    .mockResolvedValueOnce(Response.json(pending))
    .mockResolvedValueOnce(Response.json({ ...pending, hold: 'expired', actions: ['checkout'] }))
  const cache = mount(false)
  expect(await screen.findByText('00123456789')).toBeVisible()
  expect(screen.queryByText('Payment screenshot')).toBeNull()
  fireEvent.click(screen.getByText('Upload screenshot'))
  expect(screen.getByText('Send for review')).toBeDisabled()
  expect(screen.getByText(/Use invented details only/)).toBeVisible()
  const input = screen.getByLabelText(/Transfer screenshot/)
  fireEvent.change(input, { target: { files: [new File(['broken'], 'bad.png', { type: 'image/png' })] } })
  fireEvent.error(await screen.findByAltText('Transfer screenshot'))
  expect(screen.getByText(/Choose another screenshot/)).toBeVisible()
  expect(screen.queryByRole('dialog', { name: 'Payment screenshot' })).toBeNull()
  expect(screen.getByText('Send for review')).toBeDisabled()
  fireEvent.change(input, { target: { files: [new File(['image'], 'proof.png', { type: 'image/png' })] } })
  fireEvent.load(await screen.findByAltText('Transfer screenshot'))
  const viewer = within(screen.getByRole('dialog', { name: 'Payment screenshot' }))
  expect(viewer.getByAltText('Full payment screenshot')).toHaveAttribute('src', 'blob:preview')
  expect(viewer.getByText('Not sent yet')).toBeVisible()
  fireEvent.click(viewer.getByRole('button', { name: 'Back to form' }))
  expect(screen.queryByRole('dialog', { name: 'Payment screenshot' })).toBeNull()
  expect(fetcher).toHaveBeenCalledTimes(1)
  expect(screen.getByText('Send for review')).toBeEnabled()
  await act(async () => {
    await cache.invalidateQueries({ queryKey: ['orders'] })
  })
  expect(await screen.findByRole('alert')).toHaveTextContent('This order changed')
  expect(screen.getByText('Send for review')).toBeDisabled()
  expect(screen.getByText('Reserve stock & capacity')).toBeVisible()
})

it('filters the owner queue and links directly to a matching order', async () => {
  fetcher
    .mockResolvedValueOnce(Response.json({ items: [], more: false }))
    .mockResolvedValueOnce(Response.json({ items: [order], more: false }))
  mount(true, false)
  await screen.findByText('No orders yet')
  fireEvent.change(screen.getByLabelText('Filter orders by status'), {
    target: { value: 'payment_under_review' },
  })
  expect(await screen.findByRole('link', { name: /Studio stand/ })).toHaveAttribute(
    'href',
    '/owner/orders/order-01',
  )
  expect(fetcher.mock.calls[1]?.[0]).toContain('status=payment_under_review')
})

it('lets the owner configure a receiving account without losing leading zeroes', async () => {
  const queue = { items: [], more: false }
  fetcher
    .mockResolvedValueOnce(Response.json(queue))
    .mockResolvedValueOnce(Response.json(null))
    .mockResolvedValueOnce(Response.json({ version: 1 }))
    .mockResolvedValueOnce(Response.json(queue))
  mount(true, false)
  await screen.findByText('No orders yet')
  fireEvent.click(screen.getByText('Bank details'))
  const dialog = within(await screen.findByRole('dialog'))
  fireEvent.change(dialog.getByLabelText('Bank name'), { target: { value: 'Demo Bank' } })
  fireEvent.change(dialog.getByLabelText('Account holder'), { target: { value: 'Test Workshop' } })
  fireEvent.change(dialog.getByLabelText('Account number'), { target: { value: '00123456789' } })
  fireEvent.click(dialog.getByText('Save bank details'))
  expect(await screen.findByText('Bank details saved')).toBeVisible()
  const [url, init] = fetcher.mock.calls[2]!
  expect(url).toBe('/api/v1/owner/payment-account')
  expect(new Headers(init?.headers).get('X-CSRF-Token')).toBe('csrf')
  expect(JSON.parse(String(init?.body))).toEqual({
    version: 0,
    account_name: 'Test Workshop',
    bank_name: 'Demo Bank',
    account_number: '00123456789',
  })
})

it('explains missing bank details to customers without exposing account editing', async () => {
  fetcher.mockResolvedValueOnce(
    Response.json({
      ...order,
      status: 'awaiting_payment',
      payment: 'unpaid',
      actions: [],
      bank_configured: false,
      has_receipt: false,
    }),
  )
  mount(false)
  expect(await screen.findByText(/workshop is setting up bank details/)).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Bank details' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Upload screenshot' })).toBeNull()
})

it('labels rejected proof and requests a correction without asking for another transfer', async () => {
  fetcher
    .mockResolvedValueOnce(
      Response.json({
        ...order,
        status: 'awaiting_payment',
        payment: 'unpaid',
        actions: ['submit_evidence'],
        history: [
          { action: 'reject', version: 3, created_at: order.updated_at, reason: 'Reference was cropped' },
        ],
      }),
    )
    .mockResolvedValueOnce(new Response('preview', { headers: { 'Content-Type': 'image/jpeg' } }))
  mount(false)
  expect(await screen.findByText('Previous submission')).toBeVisible()
  expect(screen.getByText(/Do not repeat the transfer/)).toBeVisible()
  expect(screen.getByText('Transfer')).toHaveAttribute('aria-current', 'step')
  expect(screen.getByRole('button', { name: 'Upload screenshot' })).toBeEnabled()
  expect(screen.queryByRole('button', { name: 'Verify transfer' })).toBeNull()
})

it('keeps the checkout steps out of a paid order on hold', async () => {
  fetcher
    .mockResolvedValueOnce(
      Response.json({
        ...order,
        status: 'on_hold',
        payment: 'paid',
        credited_at: order.updated_at,
        actions: [],
        history: [{ action: 'settlement_held', version: 3, created_at: order.updated_at }],
      }),
    )
    .mockResolvedValueOnce(new Response('preview', { headers: { 'Content-Type': 'image/jpeg' } }))
  mount(false)
  expect(await screen.findByText('On hold')).toBeVisible()
  expect(screen.getByText(/credit was recorded/)).toBeVisible()
  expect(screen.queryByLabelText('Payment progress')).toBeNull()
  expect(screen.queryByText('Amount due')).toBeNull()
  expect(screen.queryByRole('button', { name: 'Upload screenshot' })).toBeNull()
})

it('copies the receiving number exactly and offers manual copying if clipboard access fails', async () => {
  const writeText = vi
    .fn()
    .mockRejectedValueOnce(new Error('Permission denied'))
    .mockResolvedValueOnce(undefined)
  const clipboard = Object.getOwnPropertyDescriptor(navigator, 'clipboard')
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } })
  try {
    fetcher.mockResolvedValueOnce(
      Response.json({
        ...order,
        status: 'awaiting_payment',
        payment: 'unpaid',
        has_receipt: false,
        actions: ['submit_evidence'],
        bank_account: {
          account_number: '00123456789',
          bank_name: 'Demo Bank',
          account_name: 'Studio',
          version: 1,
        },
      }),
    )
    mount(false)
    const copy = await screen.findByRole('button', { name: 'Copy account number' })
    expect(screen.getByText(/Do not send real money/)).toBeVisible()
    expect(screen.queryByText(/Simulation/i)).toBeNull()
    fireEvent.click(copy)
    expect(await screen.findByText(/Press and hold/)).toBeVisible()
    fireEvent.click(copy)
    expect(await screen.findByText('Copied')).toBeVisible()
    expect(writeText).toHaveBeenLastCalledWith('00123456789')
  } finally {
    if (clipboard) Object.defineProperty(navigator, 'clipboard', clipboard)
    else Reflect.deleteProperty(navigator, 'clipboard')
  }
})
