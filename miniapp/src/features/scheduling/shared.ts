import { useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { apiRequest, ApiError } from '../../lib/api/client'
import type { components } from '../../lib/api/schema'
import { useAuth } from '../auth/context'

export type Schema = components['schemas']
export type Machine = Schema['PrinterInfo']
export type Fleet = Schema['Fleet']
export type Plan = Schema['JobPlan']
export { format, period } from '../../lib/datetime'
export function duration(seconds: number) {
  const minutes = Math.ceil(seconds / 60)
  return minutes < 60
    ? minutes + ' min'
    : Math.floor(minutes / 60) + ' h' + (minutes % 60 ? ' ' + (minutes % 60) + ' min' : '')
}
export function localTime(value: Date) {
  return new Date(value.getTime() - value.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}
export const material = (key: string) =>
  key === 'both' ? 'PLA + PETG' : key.replace('dev-', '').toUpperCase()
const errors: Record<string, string> = {
  duplicate_printer: 'This printer name is in use. Choose another name.',
  bad_window: 'Choose a shift up to seven days long ending in the next 30 days.',
  calendar_changed: 'The schedule changed. Close and refresh to review the latest plan.',
  model_changed: 'Check the active slicing profiles for this material.',
  busy_calendar: 'This shift has active reservations. Resolve them before changing its hours.',
  fleet_limit: 'The simulation supports 50 printers. Update an existing shift.',
}
export function useSave() {
  const { session } = useAuth()
  const cache = useQueryClient()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const retry = useRef({ body: '', key: '' })
  async function save(
    path: `/owner/${string}`,
    data: Schema['ApprovePlan' | 'NewPrinter' | 'ChangePrinter'],
    done: () => void,
  ) {
    if (!session || busy) return
    setBusy(true)
    setError('')
    try {
      const body = JSON.stringify(data)
      if (retry.current.body !== body) retry.current = { body, key: crypto.randomUUID() }
      await apiRequest<Schema['ScheduleResult']>(path, {
        method: 'POST',
        body,
        csrfToken: session.csrf_token,
        idempotencyKey: retry.current.key,
      })
      await Promise.all(
        ['schedule', 'orders', 'stock', 'order'].map((key) => cache.invalidateQueries({ queryKey: [key] })),
      )
      done()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? (errors[err.code] ?? err.message)
          : 'Save failed. Check your connection and retry.',
      )
    } finally {
      setBusy(false)
    }
  }
  return { error, busy, save, setError }
}
