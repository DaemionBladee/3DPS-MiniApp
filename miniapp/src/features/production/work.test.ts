import { describe, expect, it } from 'vitest'
import { decision, label, next, type Action, type Job, type Work } from './work'

const job = { assignment_id: 'a', completed: 2, quantity: 3, grams: '0', waste: '0', available: '2' } as Job
const work = { version: 3, progress: { phase: 'review_required', method: 'pickup' } } as Work
function submit(action: Action, fields: Record<string, string> = {}) {
  const form = new FormData()
  form.set('reason', 'Checked manually')
  for (const [key, value] of Object.entries(fields)) form.set(key, value)
  return decision({ action, work, job }, form)
}
describe('Production decisions', () => {
  it('checks all completed copies once, including rejected units', () => {
    expect(() => submit('inspect', { passed: '1' })).toThrow(/unit totals/)
    expect(submit('inspect', { passed: '1', rejected: '1' })).toMatchObject({
      passed: 1,
      rejected: 1,
      rework: 0,
      assignment_id: 'a',
      version: 3,
    })
  })
  it('accounts for part weight, waste and unused stock', () => {
    expect(() => submit('finish', { grams: '2', waste: '0.001' })).toThrow(/reservation/)
    expect(() => submit('finish', { grams: '0', waste: '1' })).toThrow(/part weight/)
    expect(submit('finish', { grams: '1.999', waste: '0.001' })).toMatchObject({
      completed: 3,
      grams: '1.999',
      wasted_grams: '0.001',
    })
  })
  it('distinguishes a failed start and a partial print', () => {
    expect(submit('fail', { completed: '0', grams: '0', waste: '0' })).toMatchObject({
      completed: 0,
      downtime_minutes: null,
    })
    expect(submit('fail', { completed: '1', grams: '1', waste: '0', downtime: '12' })).toMatchObject({
      completed: 1,
      downtime_minutes: 12,
    })
  })
  it('requires a decision, explicit proposal and approved version', () => {
    expect(() => submit('start', { reason: '   a ' })).toThrow(/note/)
    expect(() => submit('reprint')).toThrow(/availability/)
    expect(() => submit('release_design')).toThrow(/approval/)
  })
  it('waits for approval before exposing the next action', () => {
    expect(next(work)).toBeUndefined()
    expect(next({ ...work, progress: { ...work.progress, phase: 'ready_for_fulfillment' } })).toBe('prepare')
    expect(label('dispatch', work)).toBe('Mark ready for pickup')
    expect(label('dispatch', { ...work, progress: { ...work.progress, method: 'delivery' } })).toBe(
      'Mark shipped',
    )
    expect(() => submit('dispatch')).toThrow(/customer/)
  })
})
