import { QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'
import { createQueryClient } from '../../app/query-client'
import { AuthContext, type AuthContextValue } from '../auth/context'
import Notifications from './Notifications'
import Reports from './Reports'

const fetcher = vi.fn<typeof fetch>()
const prefs = { quotations: true, support: true, orders: true, production: true, version: 1 }
const inbox = { items: [], unread: 0, more: false, preferences: prefs }
beforeEach(() => {
  fetcher.mockReset()
  vi.stubGlobal('fetch', fetcher)
})
function mount(owner: boolean, reports = false) {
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
        <MemoryRouter>{reports ? <Reports /> : <Notifications owner={owner} />}</MemoryRouter>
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
})
