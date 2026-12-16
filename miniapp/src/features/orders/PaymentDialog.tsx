import { useEffect, useRef, useState } from 'react'
import { Button } from '../../components/ui/Button'
import { ApiError, apiRequest } from '../../lib/api/client'
import { Screenshot } from './Screenshot'
import { prepareScreenshot } from './prepareScreenshot'
import { numberFor } from '../quotations/shared'
import { actionName, explain, total, type Action, type Order, type Command } from './workflow'

const errors: Record<string, string> = {
  duplicate_payment:
    'This receipt or transaction was already used. Check the original payment before continuing.',
  hold_unavailable: 'Mock materials or printer time are unavailable. Ask the workshop to check capacity.',
  blocked_release: 'The stage is still blocked. Review availability and scope before trying again.',
  estimate_changed: 'Pricing or scope has changed. The workshop needs to review this request.',
  amount_mismatch: 'Enter the exact full amount. Partial and excess transfers cannot be verified.',
  invalid_receipt: 'Crop the image to the transfer details and try again.',
  refund_reference: 'Use a different reference for the refund.',
  invalid_reference: 'Enter at least six letters or digits.',
}
export function PaymentDialog({
  order: o,
  action,
  owner,
  csrf,
  close,
  done,
  stale,
}: {
  order: Order
  action: Action
  owner: boolean
  csrf: string
  close: () => void
  done: () => Promise<void>
  stale: boolean
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const pending = useRef<{ body: string; key: string } | null>(null)
  const sending = useRef(false)
  const [busy, setBusy] = useState(false)
  const [error, fail] = useState('')
  const [changed, block] = useState(false)
  const [screenshot, select] = useState<File>()
  const reference = action === 'verify' || action === 'refund'
  useEffect(() => {
    dialog.current?.showModal()
  }, [])
  async function send(form: FormData) {
    if (sending.current || stale || changed) return
    sending.current = true
    setBusy(true)
    fail('')
    try {
      const reason = String(form.get('reason') ?? '').trim()
      const ref = String(form.get('reference') ?? '').trim()
      if (owner && reason.length < 4) throw new Error('Add a brief explanation for the audit history.')
      if (reference && ref.replace(/[ -]/g, '').length < 6)
        throw new Error('Enter at least six letters or digits.')
      const version = o.version
      let command: Command
      switch (action) {
        case 'checkout':
          command = { version, action, quotation_id: o.quotation_id }
          break
        case 'submit_evidence': {
          if (!screenshot) throw new Error('Attach a screenshot of the transfer.')
          command = { version, action, receipt_base64: await prepareScreenshot(screenshot) }
          break
        }
        case 'verify':
          command = {
            version,
            action,
            reason,
            amount: String(form.get('amount')),
            currency: 'MMK',
            reference: ref,
          }
          break
        case 'refund':
          command = { version, action, reason, reference: ref }
          break
        default:
          command = { version, action, reason }
      }
      const body = JSON.stringify(command)
      if (pending.current?.body !== body) pending.current = { body, key: crypto.randomUUID() }
      await apiRequest(
        owner ? `/owner/orders/${o.order_id}/verification` : `/orders/${o.order_id}/checkout`,
        { method: 'POST', csrfToken: csrf, body, idempotencyKey: pending.current.key },
      )
      await done()
    } catch (e) {
      if (e instanceof ApiError) {
        block(['order_changed', 'expired_hold'].includes(e.code))
        fail(errors[e.code] ?? e.message)
      } else fail(e instanceof Error ? e.message : 'Retry to check the result.')
    } finally {
      sending.current = false
      setBusy(false)
    }
  }
  const danger = ['cancel', 'reject', 'refund', 'request_refund'].includes(action)
  return (
    <dialog
      ref={dialog}
      className="sheet quotes"
      aria-labelledby="payment-title"
      onClose={close}
      onCancel={(e) => {
        if (busy) e.preventDefault()
      }}
    >
      <form
        className="q-stack"
        onSubmit={(e) => {
          e.preventDefault()
          void send(new FormData(e.currentTarget))
        }}
      >
        <div>
          <div className="eyebrow">Simulation · #{numberFor(o.order_id)}</div>
          <h2 id="payment-title">{actionName(action, o)}</h2>
        </div>
        <div className="q-notice">
          <b>{o.title}</b>
          <div className="q-amount">{total(o)}</div>
        </div>
        <p>{explain(action, o)}</p>
        {action === 'verify' && <Screenshot orderId={o.order_id} />}
        {action === 'verify' && (
          <label>
            Settled amount in MMK
            <input
              name="amount"
              inputMode="numeric"
              required
              pattern="[1-9][0-9]{0,15}"
              placeholder="Full amount"
            />
          </label>
        )}
        {reference && (
          <label>
            {action === 'refund' ? 'Refund reference' : 'Transfer reference'}
            <input
              name="reference"
              autoComplete="off"
              placeholder="Test reference"
              required
              minLength={6}
              maxLength={64}
              pattern="[A-Za-z0-9 \-]+"
            />
          </label>
        )}
        {action === 'submit_evidence' && (
          <label>
            Transfer screenshot
            <input
              name="receipt"
              required
              type="file"
              onChange={(event) => {
                fail('')
                const file = event.target.files?.[0]
                if (file && (file.size > 8388608 || !['image/png', 'image/jpeg'].includes(file.type))) {
                  select(undefined)
                  fail('Choose a PNG or JPEG screenshot up to 8 MB.')
                  event.target.value = ''
                } else select(file)
              }}
              accept="image/png,image/jpeg"
            />
            <small>PNG or JPEG · Up to 8 MB</small>
            {screenshot && <Screenshot file={screenshot} />}
          </label>
        )}
        {owner && (
          <label>
            {['cancel', 'hold', 'reject', 'request_refund'].includes(action)
              ? 'Reason visible to customer'
              : 'Internal verification note'}
            <textarea name="reason" required minLength={4} maxLength={500} rows={3} />
          </label>
        )}
        {(error || stale) && (
          <p role="alert">{stale ? 'This order changed. Close and review it again.' : error}</p>
        )}
        <div className="q-actions">
          <Button
            type="submit"
            className={danger ? 'q-danger' : ''}
            disabled={busy || stale || changed || (action === 'submit_evidence' && !screenshot)}
          >
            {busy
              ? 'Recording…'
              : action === 'submit_evidence'
                ? 'Send for review'
                : action === 'verify'
                  ? 'Confirm payment'
                  : 'Confirm'}
          </Button>
          <Button variant="ghost" disabled={busy} onClick={close}>
            {changed || stale ? 'Close' : 'Go back'}
          </Button>
        </div>
      </form>
    </dialog>
  )
}
