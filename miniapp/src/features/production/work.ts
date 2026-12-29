import type { components, operations } from '../../lib/api/schema'

export type Schema = components['schemas']
export type Command =
  operations['decide_api_v1_owner_production__rid__post']['requestBody']['content']['application/json']
export type Work = Schema['WorkDetail']
export type Job = Schema['JobView']
export type Action = Command['action']
export type Selection = { action: Action; job?: Job; work: Work }
export const phases: Record<Schema['Progress']['phase'], string> = {
  queued: 'Queued',
  paused: 'Paused',
  in_production: 'In production',
  quality_control: 'Quality check',
  review_required: 'Review needed',
  ready_for_fulfillment: 'QC passed',
  preparing: 'Preparing',
  ready_for_pickup: 'Ready for pickup',
  shipped: 'Shipped',
  fulfilled: 'Handed over',
  completed: 'Completed',
  design_review: 'Design in review',
  design_approved: 'Design approved',
}
export const labels: Record<Action, string> = {
  start: 'Start virtual print',
  pause: 'Pause job',
  resume: 'Resume job',
  finish: 'Record output',
  fail: 'Report failure',
  cancel: 'Cancel attempt',
  inspect: 'Record inspection',
  reprint: 'Approve reprint',
  prepare: 'Start packing',
  dispatch: 'Share details',
  handover: 'Confirm handover',
  close: 'Complete order',
  release_design: 'Complete design',
}
export const historyLabels: Record<Action, string> = {
  start: 'Virtual print started',
  pause: 'Job paused',
  resume: 'Job resumed',
  finish: 'Output recorded',
  fail: 'Failure reported',
  cancel: 'Attempt cancelled',
  inspect: 'Inspection recorded',
  reprint: 'Reprint approved',
  prepare: 'Packing started',
  dispatch: 'Details shared',
  handover: 'Handover confirmed',
  close: 'Order completed',
  release_design: 'Design completed',
}
export function next(work: Work): Action | undefined {
  switch (work.progress.phase) {
    case 'ready_for_fulfillment':
      return 'prepare'
    case 'preparing':
      return 'dispatch'
    case 'ready_for_pickup':
    case 'shipped':
      return 'handover'
    case 'fulfilled':
      return 'close'
    case 'design_approved':
      return work.release_version ? 'release_design' : undefined
    default:
      return
  }
}
export function label(action: Action, work: Work) {
  if (action === 'release_design' && work.digital) return 'Release design file'
  if (action === 'dispatch')
    return work.progress.method === 'pickup' ? 'Mark ready for pickup' : 'Mark shipped'
  if (action === 'handover' && work.progress.method === 'delivery') return 'Confirm delivery'
  return labels[action]
}
export function decision(s: Selection, form: FormData): Command {
  const value = (key: string) => String(form.get(key) ?? '').trim()
  const { action, work, job } = s
  const base = { reason: value('reason'), version: work.version }
  if (base.reason.length < 4) throw Error('Enter a decision note of at least four characters.')
  switch (action) {
    case 'release_design':
      if (!work.release_version) throw Error('Check approval of this design first.')
      return { ...base, action, design_version_id: work.release_version }
    case 'prepare':
    case 'handover':
    case 'close':
      return { ...base, action }
    case 'dispatch':
      if (value('details').length < 4) throw Error('Enter details for the customer.')
      return { ...base, action, details: value('details') }
  }
  if (!job) throw Error('Select the attempt again.')
  const attempt = { ...base, assignment_id: job.assignment_id }
  switch (action) {
    case 'start':
    case 'pause':
    case 'resume':
      return { ...attempt, action }
    case 'inspect': {
      const passed = Number(value('passed')),
        rejected = Number(value('rejected')),
        rework = Number(value('rework'))
      if (passed + rejected + rework !== job.completed) throw Error('Check the unit totals before saving.')
      return { ...attempt, action, passed, rejected, rework }
    }
    case 'reprint':
      if (!job.retry) throw Error('Refresh to check current availability.')
      return { ...attempt, action, token: job.retry.token }
    default: {
      const grams = value('grams') || '0',
        wasted_grams = value('waste') || '0'
      const weight = Number(grams) + Number(wasted_grams)
      if (weight > Number(job.available) + 1e-8) throw Error('The weight exceeds this item’s reservation.')
      const completed = action === 'finish' ? job.quantity : Number(value('completed'))
      if (completed && !Number(grams) && !Number(job.grams))
        throw Error('Enter the part weight for the completed units.')
      return {
        ...attempt,
        action,
        completed,
        grams,
        wasted_grams,
        downtime_minutes: action === 'fail' && value('downtime') !== '' ? Number(value('downtime')) : null,
      }
    }
  }
}
