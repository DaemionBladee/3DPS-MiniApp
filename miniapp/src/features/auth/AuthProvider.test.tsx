import { StrictMode } from 'react'
import { QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { App } from '../../app/App'
import { createQueryClient } from '../../app/query-client'
import { TelegramProvider } from '../../integrations/telegram/TelegramProvider'
import { apiRequest } from '../../lib/api/client'
import { AuthProvider } from './AuthProvider'
import { useAuth } from './context'

const testSession = (role: 'customer' | 'owner' = 'customer') => ({
  user: {
    id: '00000000-0000-4000-8000-000000000001',
    telegram_id: '12345',
    display_name: 'Test person',
    role,
  },
  capabilities:
    role === 'owner'
      ? ['auth.read_self', 'auth.logout', 'owner.auth_check']
      : ['auth.read_self', 'auth.logout'],
  csrf_token: 'test-csrf-token',
  environment: 'simulation',
})
const unauthorized = () => Response.json({ code: 'unauthenticated' }, { status: 401 })

function telegramLaunch(raw = 'raw=exact%2Blaunch&user=%7B%22id%22%3A12345%7D') {
  const unsafeRead = vi.fn(() => {
    throw new Error('Unsafe identity must not be read')
  })
  const app = {
    initData: raw,
    colorScheme: 'light' as const,
    themeParams: {},
    ready: vi.fn(),
    expand: vi.fn(),
    onEvent: vi.fn(),
    offEvent: vi.fn(),
  }
  Object.defineProperty(app, 'initDataUnsafe', { get: unsafeRead })
  window.Telegram = { WebApp: app }
  return { raw, unsafeRead }
}

function resumeApp() {
  const visibility = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
  fireEvent(document, new Event('visibilitychange'))
  visibility.mockReturnValue('visible')
  fireEvent(document, new Event('visibilitychange'))
}

function SessionTestControls() {
  const auth = useAuth()
  return (
    <>
      <button onClick={auth.refreshSession}>Recheck test session</button>
      {auth.session && (
        <button disabled={auth.isLoggingOut} onClick={() => void auth.logout()}>
          Revoke test session
        </button>
      )}
    </>
  )
}

function mount(path = '/app', strict = false) {
  const client = createQueryClient()
  client.setQueryData(['private', 'test-records'], ['private data'])
  const children = (
    <QueryClientProvider client={client}>
      <TelegramProvider>
        <AuthProvider>
          <MemoryRouter initialEntries={[path]}>
            <App />
            <SessionTestControls />
          </MemoryRouter>
        </AuthProvider>
      </TelegramProvider>
    </QueryClientProvider>
  )
  return { client, ...render(strict ? <StrictMode>{children}</StrictMode> : children) }
}

beforeEach(() => {
  vi.stubEnv('VITE_TELEGRAM_MOCK', 'false')
  delete window.Telegram
})

describe('real cookie authentication and role boundaries', () => {
  it('restores a server cookie session without resending a Telegram proof', async () => {
    telegramLaunch()
    const fetcher = vi.fn().mockResolvedValue(Response.json(testSession()))
    vi.stubGlobal('fetch', fetcher)
    mount()
    expect(await screen.findByRole('heading', { name: 'Services' })).toBeInTheDocument()
    expect(screen.getByText('Test person')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Sign out' })).not.toBeInTheDocument()
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(fetcher.mock.calls[0]?.[0]).toBe('/api/v1/auth/me')
    expect(screen.queryByRole('group', { name: 'Preview workspace' })).not.toBeInTheDocument()
  })

  it('sends exact raw initData once after a 401 even under StrictMode; role comes from the API', async () => {
    const { raw, unsafeRead } = telegramLaunch()
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(unauthorized())
      .mockResolvedValueOnce(Response.json(testSession()))
      .mockResolvedValueOnce(Response.json(testSession()))
    vi.stubGlobal('fetch', fetcher)
    mount('/owner?role=owner', true)
    expect(await screen.findByRole('heading', { name: 'Services' })).toBeInTheDocument()
    expect(fetcher).toHaveBeenCalledTimes(3)
    expect(fetcher.mock.calls[2]?.[0]).toBe('/api/v1/auth/me')
    const [path, request] = fetcher.mock.calls[1] as [string, RequestInit]
    expect(path).toBe('/api/v1/auth/telegram')
    expect(request.method).toBe('POST')
    expect(JSON.parse(request.body as string)).toEqual({ init_data: raw })
    expect(request.credentials).toBe('same-origin')
    const headers = new Headers(request.headers)
    expect(headers.has('Authorization')).toBe(false)
    expect(headers.has('X-Role')).toBe(false)
    expect(unsafeRead).not.toHaveBeenCalled()
    expect(screen.queryByRole('link', { name: 'Queues' })).not.toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Services' })).toBeInTheDocument()
  })

  it.each([true, false])(
    'confirms a delayed cookie before opening private screens (arrives: %s)',
    async (arrives) => {
      telegramLaunch()
      const missing = () => Response.json({ code: 'authentication_required' }, { status: 401 })
      const fetcher = vi
        .fn()
        .mockResolvedValueOnce(missing())
        .mockResolvedValueOnce(Response.json(testSession('owner')))
        .mockResolvedValueOnce(missing())
        .mockResolvedValueOnce(arrives ? Response.json(testSession('owner')) : missing())
        .mockResolvedValueOnce(Response.json({ low_variants: 0 }))
      vi.stubGlobal('fetch', fetcher)
      mount('/owner')
      await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(3))
      expect(screen.queryByText('Test person')).not.toBeInTheDocument()
      if (arrives) {
        await screen.findByText('Test person')
        await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(5))
      } else {
        await screen.findByText(/session cookie did not reach/)
        expect(fetcher).toHaveBeenCalledTimes(4)
        expect(screen.queryByText('Test person')).not.toBeInTheDocument()
      }
      expect(fetcher.mock.calls.slice(0, 4).map(([url]) => url)).toEqual([
        '/api/v1/auth/me',
        '/api/v1/auth/telegram',
        '/api/v1/auth/me',
        '/api/v1/auth/me',
      ])
      expect(new Headers(fetcher.mock.calls[3]?.[1].headers).has('X-Launch-Fingerprint')).toBe(true)
    },
  )

  it.each(['/', '/app', '/app/requests/new', '/app/design-projects/123', '/owner'])(
    'shows only the owner workshop for an owner opening %s',
    async (path) => {
      telegramLaunch()
      const fetcher = vi
        .fn()
        .mockResolvedValueOnce(Response.json(testSession('owner')))
        .mockResolvedValueOnce(Response.json({ low_variants: 2 }))
      vi.stubGlobal('fetch', fetcher)
      mount(path)
      expect(await screen.findByRole('heading', { name: 'Your workshop, at a glance.' })).toBeInTheDocument()
      expect(screen.getByRole('link', { name: 'Workshop' })).toHaveAttribute('href', '/owner')
      expect(screen.queryByRole('link', { name: /Customer workspace|My projects/ })).not.toBeInTheDocument()
      expect(screen.queryByRole('link', { name: '3D printing' })).not.toBeInTheDocument()
      expect(screen.getByRole('link', { name: 'Stock' })).toHaveAttribute('href', '/owner/inventory')
      expect(await screen.findByRole('link', { name: /2 filament variants are low/ })).toHaveAttribute(
        'href',
        '/owner/inventory?low=true',
      )
      expect(fetcher).toHaveBeenCalledTimes(2)
      expect(fetcher.mock.calls[1]?.[0]).toBe('/api/v1/owner/inventory?limit=1&low=true')
    },
  )

  it.each([
    '/',
    '/owner/requests/123',
    '/OWNER/designs/123',
    '/owner/design-requests/123',
    '/owner/inventory',
    '/owner/inventory/123',
  ])('shows only the customer studio for a customer opening %s', async (path) => {
    const fetcher = vi.fn().mockResolvedValue(Response.json(testSession()))
    vi.stubGlobal('fetch', fetcher)
    mount(path)
    expect(await screen.findByRole('link', { name: '3D printing' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Queues|Workshop|Stock/ })).not.toBeInTheDocument()
    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('revokes logout through the CSRF-protected API and clears private cache without auto-login', async () => {
    telegramLaunch()
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(Response.json(testSession()))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fetcher)
    const { client } = mount()
    fireEvent.click(await screen.findByRole('button', { name: 'Revoke test session' }))
    expect(await screen.findByRole('heading', { name: 'Sign-in required' })).toBeInTheDocument()
    expect(screen.getByText(/Your session ended/)).toBeInTheDocument()
    expect(client.getQueryData(['private', 'test-records'])).toBeUndefined()
    expect(fetcher).toHaveBeenCalledTimes(2)
    const [path, request] = fetcher.mock.calls[1] as [string, RequestInit]
    expect(path).toBe('/api/v1/auth/logout')
    expect(new Headers(request.headers).get('X-CSRF-Token')).toBe('test-csrf-token')
    expect(fetcher.mock.calls.some(([url]) => url === '/api/v1/auth/telegram')).toBe(false)
  })

  it('retains the session and exposes a safe retryable sign-out failure when revocation was not confirmed', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(Response.json(testSession()))
        .mockRejectedValueOnce(new TypeError('internal network detail')),
    )
    mount()
    fireEvent.click(await screen.findByRole('button', { name: 'Revoke test session' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Cannot reach the service')
    expect(screen.getByRole('button', { name: 'Revoke test session' })).not.toBeDisabled()
    expect(screen.getByRole('heading', { name: 'Services' })).toBeInTheDocument()
  })

  it('invalidates UI identity and private cache on an authenticated API 401 without replaying initData', async () => {
    telegramLaunch()
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(Response.json(testSession()))
      .mockResolvedValueOnce(unauthorized())
    vi.stubGlobal('fetch', fetcher)
    const { client } = mount()
    await screen.findByRole('heading', { name: 'Services' })
    await act(async () => {
      await expect(apiRequest('/owner/auth-check')).rejects.toMatchObject({ status: 401 })
    })
    expect(await screen.findByRole('heading', { name: 'Sign-in required' })).toBeInTheDocument()
    expect(client.getQueryData(['private', 'test-records'])).toBeUndefined()
    expect(fetcher).toHaveBeenCalledTimes(2)
  })

  it('reports connection errors and retries cookie restoration without resubmitting a launch proof', async () => {
    telegramLaunch()
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(unauthorized())
      .mockRejectedValueOnce(new TypeError('internal'))
      .mockResolvedValueOnce(unauthorized())
    vi.stubGlobal('fetch', fetcher)
    mount()
    expect(await screen.findByRole('heading', { name: 'Unable to sign in' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Check connection again' }))
    expect(await screen.findByRole('heading', { name: 'Sign-in required' })).toBeInTheDocument()
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/v1/auth/telegram')).toHaveLength(1)
  })

  it('checks the cookie again when returning to the app and detects expired sessions', async () => {
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(Response.json(testSession()))
      .mockResolvedValueOnce(unauthorized())
    vi.stubGlobal('fetch', fetcher)
    const { client } = mount()
    await screen.findByRole('heading', { name: 'Services' })
    resumeApp()
    expect(await screen.findByRole('heading', { name: 'Open in Telegram' })).toBeInTheDocument()
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual(['/api/v1/auth/me', '/api/v1/auth/me'])
    expect(client.getQueryData(['private', 'test-records'])).toBeUndefined()
  })

  it('recovers after an initial cookie-read outage using a launch proof that was never submitted', async () => {
    const { raw } = telegramLaunch()
    const fetcher = vi
      .fn()
      .mockRejectedValueOnce(new TypeError('offline before login'))
      .mockResolvedValueOnce(unauthorized())
      .mockResolvedValueOnce(Response.json(testSession()))
      .mockResolvedValueOnce(Response.json(testSession()))
    vi.stubGlobal('fetch', fetcher)
    mount()
    expect(await screen.findByRole('heading', { name: 'Unable to sign in' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Check connection again' }))
    expect(await screen.findByRole('heading', { name: 'Services' })).toBeInTheDocument()
    const submissions = fetcher.mock.calls.filter(([url]) => url === '/api/v1/auth/telegram')
    expect(submissions).toHaveLength(1)
    expect(JSON.parse((submissions[0]?.[1] as RequestInit).body as string)).toEqual({ init_data: raw })
  })

  it('allows a genuinely new proof after logout in a reused provider but never replays the logout proof', async () => {
    telegramLaunch('launch=before-logout')
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(Response.json(testSession()))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(unauthorized())
      .mockResolvedValueOnce(unauthorized())
      .mockResolvedValueOnce(Response.json(testSession()))
      .mockResolvedValueOnce(Response.json(testSession()))
    vi.stubGlobal('fetch', fetcher)
    mount()
    fireEvent.click(await screen.findByRole('button', { name: 'Revoke test session' }))
    await screen.findByRole('heading', { name: 'Sign-in required' })
    fireEvent.click(screen.getByRole('button', { name: 'Check sign-in again' }))
    await screen.findByText(/Your session ended/)
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/v1/auth/telegram')).toHaveLength(0)
    window.Telegram!.WebApp!.initData = 'launch=fresh-after-logout'
    fireEvent.click(screen.getByRole('button', { name: 'Check sign-in again' }))
    expect(await screen.findByRole('heading', { name: 'Services' })).toBeInTheDocument()
    const submissions = fetcher.mock.calls.filter(([url]) => url === '/api/v1/auth/telegram')
    expect(submissions).toHaveLength(1)
    expect(JSON.parse((submissions[0]?.[1] as RequestInit).body as string)).toEqual({
      init_data: 'launch=fresh-after-logout',
    })
  })

  it('recovers from a rejected launch only when a different proof is supplied', async () => {
    telegramLaunch('launch=rejected')
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(unauthorized())
      .mockResolvedValueOnce(unauthorized())
      .mockResolvedValueOnce(unauthorized())
      .mockResolvedValueOnce(unauthorized())
      .mockResolvedValueOnce(Response.json(testSession()))
      .mockResolvedValueOnce(Response.json(testSession()))
    vi.stubGlobal('fetch', fetcher)
    mount()
    await screen.findByRole('heading', { name: 'Sign-in required' })
    fireEvent.click(screen.getByRole('button', { name: 'Check sign-in again' }))
    await screen.findByText(/Your session ended/)
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/v1/auth/telegram')).toHaveLength(1)
    window.Telegram!.WebApp!.initData = 'launch=new-after-rejection'
    fireEvent.click(screen.getByRole('button', { name: 'Check sign-in again' }))
    expect(await screen.findByRole('heading', { name: 'Services' })).toBeInTheDocument()
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/v1/auth/telegram')).toHaveLength(2)
  })

  it('accepts a fresh Telegram proof after session expiry without replaying the expired launch', async () => {
    telegramLaunch('launch=expired-session')
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(Response.json(testSession()))
      .mockResolvedValueOnce(unauthorized())
      .mockResolvedValueOnce(unauthorized())
      .mockResolvedValueOnce(Response.json(testSession()))
      .mockResolvedValueOnce(Response.json(testSession()))
    vi.stubGlobal('fetch', fetcher)
    mount()
    await screen.findByRole('heading', { name: 'Services' })
    resumeApp()
    await screen.findByRole('heading', { name: 'Sign-in required' })
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/v1/auth/telegram')).toHaveLength(0)
    window.Telegram!.WebApp!.initData = 'launch=fresh-after-expiry'
    fireEvent.click(screen.getByRole('button', { name: 'Check sign-in again' }))
    await screen.findByRole('heading', { name: 'Services' })
    const submissions = fetcher.mock.calls.filter(([url]) => url === '/api/v1/auth/telegram')
    expect(submissions).toHaveLength(1)
    expect(JSON.parse((submissions[0]?.[1] as RequestInit).body as string)).toEqual({
      init_data: 'launch=fresh-after-expiry',
    })
  })

  it('coalesces recovery checks with an in-flight login instead of submitting the proof twice', async () => {
    telegramLaunch('launch=concurrent-recovery')
    let finishLogin: ((response: Response) => void) | undefined
    const pendingLogin = new Promise<Response>((resolve) => {
      finishLogin = resolve
    })
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(unauthorized())
      .mockReturnValueOnce(pendingLogin)
      .mockResolvedValueOnce(unauthorized())
      .mockResolvedValueOnce(Response.json(testSession()))
    vi.stubGlobal('fetch', fetcher)
    mount('/app', true)
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2))
    fireEvent.click(screen.getByRole('button', { name: 'Recheck test session' }))
    fireEvent.click(screen.getByRole('button', { name: 'Recheck test session' }))
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(3))
    await act(async () => {
      finishLogin?.(Response.json(testSession()))
    })
    expect(await screen.findByRole('heading', { name: 'Services' })).toBeInTheDocument()
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/v1/auth/telegram')).toHaveLength(1)
  })

  it('does not let a stale cookie-read failure overwrite a newer restored session', async () => {
    let rejectStaleRead: ((reason: unknown) => void) | undefined
    const staleRead = new Promise<Response>((_resolve, reject) => {
      rejectStaleRead = reject
    })
    const fetcher = vi.fn().mockReturnValueOnce(staleRead).mockResolvedValueOnce(Response.json(testSession()))
    vi.stubGlobal('fetch', fetcher)
    mount()
    fireEvent.click(screen.getByRole('button', { name: 'Recheck test session' }))
    await screen.findByRole('heading', { name: 'Services' })
    await act(async () => {
      rejectStaleRead?.(new TypeError('late stale failure'))
    })
    expect(screen.getByRole('heading', { name: 'Services' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Unable to sign in' })).not.toBeInTheDocument()
  })

  it('keeps explicit local mocks isolated from API sessions and production cannot enable them', async () => {
    vi.stubEnv('VITE_TELEGRAM_MOCK', 'true')
    const fetcher = vi.fn()
    vi.stubGlobal('fetch', fetcher)
    const view = mount('/owner')
    expect(await screen.findByRole('heading', { name: 'Your workshop, at a glance.' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Sign out' })).not.toBeInTheDocument()
    expect(fetcher).not.toHaveBeenCalled()
    view.unmount()
    vi.stubEnv('DEV', false)
    vi.stubEnv('PROD', true)
    fetcher.mockResolvedValue(unauthorized())
    mount('/owner?mock=true&role=owner')
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Open in Telegram' })).toBeInTheDocument())
    expect(screen.queryByRole('group', { name: 'Preview workspace' })).not.toBeInTheDocument()
  })
})
