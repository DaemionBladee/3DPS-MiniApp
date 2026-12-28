import type { components, operations } from '../../lib/api/schema'
import { price } from '../quotations/shared'

export type Order = components['schemas']['OrderDetail']
export type Row = components['schemas']['OrderRow']
export type Action = Order['actions'][number]
export type Command =
  | operations['checkout_api_v1_orders__rid__checkout_post']['requestBody']['content']['application/json']
  | operations['verification_api_v1_owner_orders__rid__verification_post']['requestBody']['content']['application/json']
export const total = (o: Row) => price(o.amount, o.currency)
export const status: Record<Row['status'], string> = {
  awaiting_payment: 'Awaiting payment',
  payment_under_review: 'Under review',
  confirmed: 'Confirmed',
  on_hold: 'On hold',
  refund_pending: 'Refund pending',
  refunded: 'Refunded',
  cancelled: 'Cancelled',
}
export const history: Record<string, string> = {
  created: 'Order opened',
  checkout: 'Bank details issued',
  submit_evidence: 'Screenshot submitted',
  reject: 'Screenshot declined',
  verify: 'Transfer verified and released',
  settlement_held: 'Credit recorded · resources unavailable',
  hold: 'Order paused',
  resume: 'Order resumed',
  cancel: 'Order cancelled',
  request_refund: 'Refund requested',
  refund: 'Refund recorded',
}
export function actionName(action: Action, o: Order) {
  switch (action) {
    case 'checkout':
      return o.stage === 'design' ? 'View bank details' : 'Reserve stock & capacity'
    case 'submit_evidence':
      return 'Upload screenshot'
    case 'verify':
      return 'Verify transfer'
    case 'reject':
      return 'Reject screenshot'
    case 'hold':
      return 'Place on hold'
    case 'resume':
      return o.payment === 'paid' ? 'Recheck & release' : 'Resume order'
    case 'cancel':
      return 'Cancel order'
    case 'request_refund':
      return 'Start refund'
    case 'refund':
      return 'Confirm test refund'
  }
}
export function guidance(o: Order, owner: boolean) {
  const design = o.stage === 'design'
  if (o.currency !== 'MMK')
    return 'This historical order is read-only. Contact the workshop for a new MMK quotation.'
  switch (o.status) {
    case 'awaiting_payment':
      if (Date.parse(o.due_at) <= Date.parse(o.server_time))
        return 'Checkout expired. Contact the workshop to arrange a new request.'
      if (!o.bank_configured)
        return owner
          ? 'Add your test bank account before the customer can check out.'
          : 'The workshop is setting up bank details. Please check back later.'
      if (owner) return 'Waiting for the customer to submit a transfer screenshot.'
      if (o.has_receipt && o.actions.includes('submit_evidence'))
        return 'Check the reason below and upload a corrected screenshot. Do not repeat the transfer.'
      if (o.bank_account)
        return 'Use the exact amount and account below for your test transfer. Then attach the screenshot.'
      if (design) return 'View the receiving account, then upload a test transfer screenshot.'
      return o.hold === 'expired'
        ? 'Your reservation expired. Reserve material and printer time to view bank details.'
        : 'Reserve material and printer time to view bank details.'
    case 'payment_under_review':
      if (owner && !o.has_receipt)
        return 'A screenshot is missing. Reject this submission and ask for a new screenshot.'
      return owner
        ? 'Check your bank statement for the full amount before verifying.'
        : 'Screenshot received. The workshop will verify your transfer manually. Please do not pay again.'
    case 'confirmed':
      return design
        ? 'Payment verified. The agreed design scope is ready for proof work.'
        : o.schedule_state === 'queued'
          ? 'The workshop approved your simulated print schedule. Printing has not started.'
          : 'Payment verified. Filament and printer time are reserved. Waiting for the owner to approve the schedule.'
    case 'on_hold':
      return o.history[0]?.action === 'settlement_held'
        ? 'The credit was recorded but resources were unavailable. The workshop must reserve again or refund the full amount.'
        : 'Work is paused. The workshop must resolve the issue before this stage can continue.'
    case 'refund_pending':
      return 'The full test refund is pending. Work remains blocked until the refund is recorded.'
    case 'refunded':
      return 'The full test amount was returned. The original credit remains in the ledger.'
    case 'cancelled':
      return 'This order closed without a payment.'
  }
}
export function explain(action: Action, o: Order) {
  switch (action) {
    case 'verify':
      return 'Check the recipient and full credit on your test statement before releasing this stage.'
    case 'reject':
      return 'The customer can submit corrected evidence while checkout is open.'
    case 'hold':
      return 'This pauses the stage. The customer will see your reason.'
    case 'resume':
      return 'The server will recheck this stage before resuming. This does not start production.'
    case 'request_refund':
      return 'This blocks further work and starts a full test refund. This step cannot be undone.'
    case 'refund':
      return 'Record a separate refund transaction after checking the full mock transfer.'
    case 'cancel':
      return 'Close this unpaid order permanently. The customer will see your reason.'
    case 'submit_evidence':
      return 'Use invented details only. Show the recipient, amount and transfer reference.'
    case 'checkout':
      return guidance(o, false)
  }
}
