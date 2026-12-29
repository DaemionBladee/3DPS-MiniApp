import { QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'
import { createQueryClient } from '../../app/query-client'
import { AuthContext, type AuthContextValue } from '../auth/context'
import Notifications from './Notifications'
import Reports from './Reports'
import Support from './Support'
import { deskPath } from './desk'

const fetcher = vi.fn<typeof fetch>()
const prefs = { quotations: true, support: true, orders: true, production: true, version: 1 }
const inbox = { items: [], unread: 0, more: false, preferences: prefs }
beforeEach(() => {
  fetcher.mockReset()
  vi.stubGlobal('fetch', fetcher)
})
function mount(owner: boolean, reports = false, thread?: string) {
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
  render(
    <QueryClientProvider client={createQueryClient()}>
      <AuthContext.Provider value={auth}>
        <MemoryRouter initialEntries={[thread ? '/owner/support/' + thread : '/']}>
          <Routes>
            <Route path="/" element={reports ? <Reports /> : <Notifications owner={owner} />} />
            <Route path="/owner/support/:requestId" element={<Support owner={owner} />} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>
    </QueryClientProvider>,
  )
}

it('shows a customer confirmation after updating private chat settings', async () => {
  let saved = prefs
  fetcher.mockImplementation(async (_url, init) => {
    if (init?.method === 'POST') {
      saved = { ...prefs, support: false, version: 2 }
      return Response.json({ version: 2 })
    }
    return Response.json({ ...inbox, preferences: saved })
  })
  mount(false)
  expect(screen.queryByText('Delivery issues')).toBeNull()
  fireEvent.click(screen.getByText('Settings'))
  fireEvent.click(await screen.findByRole('switch', { name: 'Support messages' }))
  fireEvent.click(screen.getByText('Save preferences'))
  expect(await screen.findByText('Preferences saved.')).toBeVisible()
  expect(screen.getByText('Save preferences')).toBeDisabled()
  expect(screen.getByRole('switch', { name: 'Support messages' })).not.toBeChecked()
  expect(fetcher.mock.calls.find(([, init]) => init?.method === 'POST')?.[1]?.body).toEqual(
    JSON.stringify({ ...prefs, support: false }),
  )
})

it('requires owner confirmation and reuses the retry key after a lost response', async () => {
  const failed = {
    id: 'event',
    title: 'Customer needs support',
    attempts: 6,
    recipient: 'owner',
    error: 'provider_unavailable',
    created_at: '2026-01-01T00:00:00Z',
    correlation_id: 'trace',
    retry_at: null,
  }
  const attempts: RequestInit[] = []
  fetcher.mockImplementation(async (url, init) => {
    if (init?.method === 'POST') {
      expect(url).toBe('/api/v1/owner/notifications/event/retry')
      attempts.push(init)
      if (attempts.length === 1) throw new Error('disconnected')
      return Response.json({ version: 6 })
    }
    const items = attempts.length === 2 ? [] : [failed]
    return Response.json(
      String(url).includes('/failures') ? { items, dead: items.length, retrying: 0, more: false } : inbox,
    )
  })
  mount(true)
  fireEvent.click(screen.getByText('Delivery issues'))
  fireEvent.click(await screen.findByText('Review retry'))
  expect(attempts).toHaveLength(0)
  fireEvent.click(screen.getByText('Confirm retry'))
  expect(await screen.findByRole('alert')).toHaveTextContent(/Cannot reach/)
  fireEvent.click(screen.getByText('Confirm retry'))
  expect(await screen.findByText('Queued for delivery.')).toBeVisible()
  expect(attempts).toHaveLength(2)
  const key = new Headers(attempts[0]?.headers).get('Idempotency-Key')
  expect(key).toBeTruthy()
  for (const init of attempts) {
    expect(init.body).toBe('{"version":6}')
    expect(new Headers(init.headers).get('X-CSRF-Token')).toBe('csrf')
    expect(new Headers(init.headers).get('Idempotency-Key')).toBe(key)
  }
})

it('keeps distinct currencies and exact decimals for large credits and refund-only periods', async () => {
  const row = {
    payments: 0,
    credits: 0,
    refunds: 1,
    received: '0E-8',
    returned: '0.125',
    awaiting_review: 0,
    net: '-0.125',
  }
  fetcher.mockResolvedValueOnce(
    Response.json({
      mode: 'live',
      since: null,
      until: '2026-01-01T00:00:00Z',
      balances: [
        { ...row, currency: 'MMK' },
        { ...row, currency: 'XTR', net: '9007199254740993' },
      ],
      usage: [],
      total_grams: '0',
      total_cost_mmk: '0',
      waste_grams: '0',
    }),
  )
  mount(true, true)
  expect(await screen.findByText('-0.125')).toBeVisible()
  expect(screen.getByText('9,007,199,254,740,993')).toBeVisible()
  expect(screen.getAllByText(/Net receipts ·/)).toHaveLength(2)
  expect(fetcher.mock.calls[0]?.[0]).toBe('/api/v1/owner/reports/summary?mode=live&days=30')
  expect(screen.getByRole('button', { name: 'Actuals', pressed: true })).toBeVisible()
  expect(screen.queryByText(/live|simulation/i)).toBeNull()
  fetcher.mockResolvedValueOnce(
    Response.json({
      mode: 'simulation',
      since: null,
      until: '2026-01-01T00:00:00Z',
      balances: [],
      usage: [],
      total_grams: '0',
      total_cost_mmk: '0',
      waste_grams: '0',
    }),
  )
  fireEvent.click(screen.getByRole('button', { name: 'Test data' }))
  expect(await screen.findByText('No payment activity')).toBeVisible()
  expect(fetcher.mock.calls[1]?.[0]).toBe('/api/v1/owner/reports/summary?mode=simulation&days=30')
  expect(screen.queryByText(/live|simulation/i)).toBeNull()
})

const id = '00000000-0000-4000-8000-000000000123'
it('renders the customer and message as literal text and omits untrusted links', async () => {
  const customer = 'Rin <em>Admin</em>'
  const body = '<img src="broken"> & "quoted" <b>message</b>'
  fetcher.mockResolvedValue(
    Response.json({
      topic: { id, customer, stage: 'design', state: 'owner', version: 1, path: '//example.org' },
      messages: [{ body, sequence: 1, author_role: 'customer', created_at: '2026-01-01T00:00:00Z' }],
    }),
  )
  mount(true, false, id)
  expect(await screen.findByText(body)).toBeVisible()
  expect(screen.getByText(customer)).toBeVisible()
  expect(document.querySelector('.desk-panel img, .desk-panel em, .desk-bubble b')).toBeNull()
  expect(screen.queryByRole('link', { name: /View request/ })).toBeNull()
})

it('only opens known communication destinations for this role', () => {
  for (const path of [
    '//example.org/orders/' + id,
    'https://example.org',
    '/app/orders/' + id + '?next=elsewhere',
    '/app/support/%2e%2e',
    '/app/jobs/' + id,
    '/owner/orders/' + id,
    '/owner/inventory?low=true',
  ])
    expect(deskPath(path, false)).toBeUndefined()
  for (const path of ['/owner/inventory?low=true', '/owner/jobs/' + id, '/owner/work/' + id])
    expect(deskPath(path, true)).toBe(path)
  expect(deskPath('/app/design-requests/' + id, false)).toBe('/app/design-requests/' + id)
})

it('does not acknowledge a notice with an invalid destination', async () => {
  fetcher.mockResolvedValue(
    Response.json({
      ...inbox,
      items: [
        {
          id,
          category: 'orders',
          title: 'Order update',
          path: 'https://example.org',
          unread: true,
          created_at: '2026-01-01T00:00:00Z',
        },
      ],
    }),
  )
  mount(false)
  const link = await screen.findByRole('button', { name: /Order update/ })
  expect(link).toBeDisabled()
  fireEvent.click(link)
  expect(fetcher).toHaveBeenCalledTimes(1)
})
