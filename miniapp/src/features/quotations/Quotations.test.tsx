import { QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'
import { createQueryClient } from '../../app/query-client'
import { AuthContext, type AuthContextValue } from '../auth/context'
import Quotations from './Quotations'
import { price, type State } from './shared'

const fetcher = vi.fn<typeof fetch>()
const json = (body: unknown, status = 200) => Response.json(body, { status })
const request = {
  request_id: 'project-a',
  customer: 'Rin',
  title: 'Studio stand',
  stage: 'printing',
  service_type: 'printing',
  version: 2,
  submitted_at: '2026-01-01T10:00:00Z',
  total: '15500.00000000',
  currency_code: 'MMK',
  expires_at: '2026-01-01T11:00:00Z',
}
const offer = {
  ...request,
  id: 'document-01',
  status: 'test_issued',
  issued_at: '2026-01-01T10:30:00Z',
  lines: [{ description: 'Stand assembly', quantity: 2, unit_price: '7750', subtotal: '15500' }],
  notes: 'Includes finishing',
}
const review = (status: State = 'issued') => ({
  item: { ...request, status },
  server_time: '2026-01-01T10:40:00Z',
  sequence: 4,
  documents: [offer],
  requirements: [],
  history: [],
  can_accept: status === 'issued',
})
function mount(detail = true, owner = false) {
  const base = owner ? '/owner/quotations' : '/app/quotations'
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
        <MemoryRouter initialEntries={[base + (detail ? '/project-a' : '')]}>
          <Routes>
            <Route path={base + '/:requestId?'} element={<Quotations owner={owner} />} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>
    </QueryClientProvider>,
  )
  return cache
}
beforeEach(() => {
  fetcher.mockReset()
  vi.stubGlobal('fetch', fetcher)
  vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  Object.defineProperty(HTMLDialogElement.prototype, 'showModal', {
    configurable: true,
    value(this: HTMLDialogElement) {
      this.open = true
    },
  })
})
it('preserves decimal strings through presentation', () => {
  expect(price('99999999999999.01000000', 'MMK')).toBe('99,999,999,999,999.01 MMK')
})
it('shows owner loading, network failure and empty state on retry', async () => {
  fetcher
    .mockRejectedValueOnce(new Error('offline'))
    .mockResolvedValueOnce(json({ items: [], counts: {}, more: false }))
  mount(false, true)
  expect(screen.getByText('Loading quotations…')).toBeVisible()
  await screen.findByText('Couldn’t load quotations')
  fireEvent.click(screen.getByRole('button', { name: /retry|try again/i }))
  await screen.findByText('Your desk is clear')
})
it('loads customer counts and links to the request', async () => {
  fetcher.mockResolvedValueOnce(
    json({ items: [{ ...request, status: 'issued' }], counts: { issued: 1 }, more: false }),
  )
  mount(false)
  expect(await screen.findByRole('link', { name: /Studio stand/ })).toHaveAttribute(
    'href',
    '/app/quotations/project-a',
  )
  expect(screen.getByRole('button', { name: 'Review offer 1' })).toBeVisible()
})
it.each(['expired', 'rejected', 'accepted'] as const)(
  'preserves the %s document without action buttons',
  async (status) => {
    fetcher.mockResolvedValueOnce(
      json({
        ...review(status),
        documents: [{ ...offer, status: status === 'rejected' ? 'test_declined' : 'test_' + status }],
      }),
    )
    mount()
    await screen.findByText('Stand assembly')
    expect(screen.getByText('2 × 7,750 MMK')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Accept quotation' })).toBeNull()
  },
)
it('requires a non-blank question and presents API failure without premature success', async () => {
  fetcher
    .mockResolvedValueOnce(json(review()))
    .mockResolvedValueOnce(json({ code: 'quotation_expired' }, 409))
    .mockResolvedValueOnce(json(review('expired')))
  mount()
  fireEvent.click(await screen.findByText('Ask a question'))
  fireEvent.change(screen.getByRole('textbox'), { target: { value: '  ' } })
  expect(screen.getByText('Send message')).toBeDisabled()
  fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Can you confirm the finish?' } })
  fireEvent.click(screen.getByText('Send message'))
  await screen.findByText(/quotation expired/i)
  expect(screen.queryByText('Question sent')).toBeNull()
  expect(screen.getByText('Send message')).toBeDisabled()
  fireEvent.click(screen.getByText('Close'))
  await screen.findByText(/This version has expired/)
})
it('retains an idempotency key on a lost response and waits for confirmed acceptance', async () => {
  let resolve!: (value: Response) => void
  const promise = new Promise<Response>((done) => {
    resolve = done
  })
  fetcher
    .mockResolvedValueOnce(json(review()))
    .mockRejectedValueOnce(new Error('offline'))
    .mockReturnValueOnce(promise)
    .mockResolvedValueOnce(json(review('accepted')))
  mount()
  fireEvent.click(await screen.findByText('Accept quotation'))
  const dialog = within(screen.getByRole('dialog'))
  expect(dialog.getByText('Test offer, version 2')).toBeVisible()
  expect(dialog.getByText('15,500 MMK')).toBeVisible()
  fireEvent.click(dialog.getByText('Confirm acceptance'))
  await dialog.findByText(/Cannot reach/)
  fireEvent.click(dialog.getByText('Confirm acceptance'))
  expect(dialog.getByText('Sending…')).toBeDisabled()
  expect(screen.queryByText('Acceptance recorded')).toBeNull()
  const posts = fetcher.mock.calls.filter(([, options]) => options?.method === 'POST')
  expect(posts).toHaveLength(2)
  const keys = posts.map(([, opts]) => new Headers(opts?.headers).get('Idempotency-Key'))
  expect(keys[0]).toBeTruthy()
  expect(keys[1]).toBe(keys[0])
  resolve(json({ status: 'accepted', sequence: 5 }))
  await screen.findByText('Acceptance recorded')
})

it('keeps the original offer visible and blocks acceptance across a refresh', async () => {
  const updated = { ...offer, version: 3, total: '18000' }
  fetcher.mockResolvedValueOnce(json(review())).mockResolvedValueOnce(
    json({
      ...review(),
      sequence: 6,
      item: { ...review().item, version: 3 },
      documents: [updated],
    }),
  )
  const cache = mount()
  fireEvent.click(await screen.findByText('Accept quotation'))
  await act(async () => {
    await cache.invalidateQueries()
  })
  const dialog = within(screen.getByRole('dialog'))
  expect(await dialog.findByRole('alert')).toHaveTextContent(/version has changed/i)
  expect(dialog.getByText('Test offer, version 2')).toBeVisible()
  expect(dialog.getByText('15,500 MMK')).toBeVisible()
  expect(dialog.getByText('Confirm acceptance')).toBeDisabled()
  fireEvent.click(dialog.getByText('Close'))
  fireEvent.click(screen.getByText('Accept quotation'))
  expect(within(screen.getByRole('dialog')).getByText('18,000 MMK')).toBeVisible()
  expect(fetcher).toHaveBeenCalledTimes(2)
})

it('protects unsaved owner edits when another session updates the same draft', async () => {
  const draft = {
    ...review('draft'),
    documents: [
      { ...offer, status: 'draft', validity_minutes: 30, internal_notes: '', estimate_id: 'cost-1' },
    ],
    can_prepare: true,
    estimate: { id: 'cost-1', expires_at: request.expires_at, lines: [], eligibility_rules: [] },
  }
  fetcher.mockResolvedValueOnce(json(draft)).mockResolvedValueOnce(json({ ...draft, sequence: 5 }))
  const cache = mount(true, true)
  fireEvent.click(await screen.findByText('Edit draft'))
  fireEvent.change(screen.getByLabelText('Customer notes'), { target: { value: 'Keep this note' } })
  await act(async () => {
    await cache.invalidateQueries()
  })
  expect(await screen.findByRole('alert')).toHaveTextContent(/version has changed/i)
  expect(screen.getByLabelText('Customer notes')).toHaveValue('Keep this note')
  expect(screen.getByText('Save draft')).toBeDisabled()
  fireEvent.click(screen.getByText('Discard edits and close'))
  expect(screen.getByText('Edit draft')).toBeVisible()
  expect(fetcher).toHaveBeenCalledTimes(2)
})
