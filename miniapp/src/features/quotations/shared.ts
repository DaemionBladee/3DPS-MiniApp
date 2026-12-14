import type { components, operations } from '../../lib/api/schema'
export type Schema = components['schemas']
export type Review = Schema['CustomerReview'] | Schema['OwnerReview']
export type Doc = Schema['Document'] | Schema['PrivateDocument']
export type Item = Schema['QueueItem']
export type State = Item['status']
export type Command =
  | operations['owner_decision_api_v1_owner_quotations__request_id__post']['requestBody']['content']['application/json']
  | operations['customer_decision_api_v1_quotations__request_id__post']['requestBody']['content']['application/json']
export type Action = Command['action']
export type Submit = (body: Command) => Promise<void>
export const date = (iso: string) =>
  new Date(iso).toLocaleString('en-GB', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
export const price = (value: string, currency: string) => {
  const [whole = '', fraction = ''] = value.split('.')
  const rest = fraction.replace(/0+$/, '')
  return whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (rest ? '.' + rest : '') + ' ' + currency
}
export const numberFor = (id: string) => id.slice(0, 8).toUpperCase()
export const stageName = (item: Item) => (item.stage === 'design' ? 'Custom design' : '3D printing')
export function labels(owner: boolean): Record<State | 'soon', string> {
  return {
    pending_review: owner ? 'Needs review' : 'In review',
    clarification_requested: owner ? 'Awaiting reply' : 'Reply needed',
    changes_requested: owner ? 'New question' : 'Question sent',
    draft: 'Draft',
    issued: owner ? 'Issued' : 'Review offer',
    expired: 'Expired',
    soon: 'Due in 15 min',
    accepted: 'Accepted',
    rejected: 'Rejected',
  }
}
