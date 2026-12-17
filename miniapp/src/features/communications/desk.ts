import { useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { apiRequest, ApiError } from '../../lib/api/client'
import type { components } from '../../lib/api/schema'
import { useAuth } from '../auth/context'

export type Schema = components['schemas']
type Path = `/${string}`
export const home = (owner: boolean) => (owner ? '/owner' : '/app')

export function useDesk<T>(path: Path) {
  const { session } = useAuth()
  return useQuery({
    queryKey: ['communications', session?.user.id, session?.user.role, path],
    queryFn: ({ signal }) => apiRequest<T>(path, { signal }),
    enabled: !!session,
    refetchInterval: 30000,
    staleTime: 0,
    retry: false,
  })
}

export function useDecision() {
  const { session } = useAuth()
  const cache = useQueryClient()
  const retry = useRef({ signature: '', key: '' })
  const sending = useRef(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function post(path: Path, payload: object, done: () => void) {
    if (!session || sending.current) return
    sending.current = true
    setBusy(true)
    setError('')
    const body = JSON.stringify(payload)
    const signature = path + body
    if (retry.current.signature !== signature) retry.current = { signature, key: crypto.randomUUID() }
    try {
      await apiRequest<Schema['CommunicationResult']>(path, {
        method: 'POST',
        body,
        csrfToken: session.csrf_token,
        idempotencyKey: retry.current.key,
      })
      retry.current = { signature: '', key: '' }
      await cache.invalidateQueries({ queryKey: ['communications'] })
      done()
    } catch (e) {
      if (e instanceof ApiError && e.status === 409)
        await cache.invalidateQueries({ queryKey: ['communications'] })
      setError(e instanceof ApiError ? e.message : 'Could not save. Please try again.')
    } finally {
      sending.current = false
      setBusy(false)
    }
  }
  return { post, busy, error }
}
