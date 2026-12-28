import { useCopy } from '../../i18n/language'
import { useEffect, useRef, useState } from 'react'
import { ImagePlus, LockKeyhole, ShieldCheck, X, Send } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { ApiError, apiRequest } from '../../lib/api/client'
import { Recipient } from './BankAccount'
import { ReceiptPreview, Screenshot } from './Screenshot'
import { prepareScreenshot } from './prepareScreenshot'
import { numberFor } from '../quotations/shared'
import { actionName, explain, total, type Action, type Order, type Command } from './workflow'

const errors: Record<string, string> = {
  duplicate_payment:
    'This receipt or transaction was already used. Check the original payment before continuing.',
  hold_unavailable:
    'Filament or test printer time is unavailable. Ask the workshop to check stock and capacity.',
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
  const copy = useCopy()

  const dialog = useRef<HTMLDialogElement>(null)
  const pending = useRef<{ body: string; key: string } | null>(null)
  const sending = useRef(false)
  const [busy, setBusy] = useState(false)
  const [error, fail] = useState('')
  const [changed, block] = useState(false)
  const [proofReady, setProofReady] = useState(false)
  const awaitingProof = (action === 'verify' || action === 'submit_evidence') && !proofReady
  const [screenshot, select] = useState<File>()
  const reference = action === 'verify' || action === 'refund'
  useEffect(() => {
    dialog.current?.showModal()
  }, [])
  async function send(form: FormData) {
    if (sending.current || stale || changed || awaitingProof) return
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
  const verifying = action === 'verify'
  const uploading = action === 'submit_evidence'
  const danger = ['cancel', 'reject', 'refund', 'request_refund'].includes(action)
  return (
    <dialog
      ref={dialog}
      className={'sheet quotes payment-sheet' + (verifying ? ' verification-sheet' : '')}
      aria-labelledby="payment-title"
      onClose={close}
      onCancel={(e) => {
        if (busy) e.preventDefault()
      }}
    >
      <form
        className="payment-form"
        onSubmit={(e) => {
          e.preventDefault()
          void send(new FormData(e.currentTarget))
        }}
      >
        <header className="payment-form-heading">
          <div>
            <div className="eyebrow">
              {copy('Simulation · Order #')}
              {numberFor(o.order_id)}
            </div>
            <h2 id="payment-title">{copy(actionName(action, o))}</h2>
          </div>
          <button
            type="button"
            className="icon-button"
            aria-label={copy('Close form')}
            disabled={busy}
            onClick={close}
          >
            <X />
          </button>
        </header>
        <div className="payment-form-body">
          <div className="payment-evidence">
            <div className="payment-reference">
              <small>{verifying ? o.customer : o.title}</small>
              <strong>{total(o)}</strong>
              {verifying && o.bank_account && <Recipient account={o.bank_account} />}
            </div>
            {verifying && <ReceiptPreview order={o} onReady={setProofReady} />}
          </div>
          <div className="payment-inputs">
            {verifying && (
              <h3 className="payment-caption">
                <ShieldCheck size={18} />
                {copy('Statement details')}
              </h3>
            )}
            <p>{copy(explain(action, o))}</p>
            {verifying && (
              <label>
                {copy('Settled amount in MMK')}{' '}
                <input
                  name="amount"
                  inputMode="numeric"
                  required
                  pattern="[1-9][0-9]{0,15}"
                  placeholder={copy('Enter credited amount')}
                  autoComplete="off"
                />
              </label>
            )}
            {reference && (
              <label>
                {action === 'refund' ? copy('Refund reference') : copy('Transfer reference')}
                <input
                  name="reference"
                  autoComplete="off"
                  placeholder={verifying ? copy('Bank transaction ID') : copy('Test reference')}
                  required
                  minLength={6}
                  maxLength={64}
                  pattern="[A-Za-z0-9 \-]+"
                />
              </label>
            )}
            {uploading && (
              <label className={'file-drop' + (screenshot ? ' selected' : '')}>
                <ImagePlus size={23} />
                <span>
                  {screenshot ? copy('Replace screenshot') : copy('Choose screenshot')}
                  <small>{copy('PNG or JPEG · Up to 8 MB')}</small>
                </span>
                <input
                  aria-label={copy('Transfer screenshot')}
                  disabled={busy}
                  name="receipt"
                  required
                  type="file"
                  onChange={(event) => {
                    fail('')
                    setProofReady(false)
                    const file = event.target.files?.[0]
                    if (file && (file.size > 8388608 || !['image/png', 'image/jpeg'].includes(file.type))) {
                      select(undefined)
                      fail('Choose a PNG or JPEG screenshot up to 8 MB.')
                      event.target.value = ''
                    } else select(file)
                  }}
                  accept="image/png,image/jpeg"
                />
              </label>
            )}
            {screenshot && <Screenshot beforeSubmit file={screenshot} onReady={setProofReady} />}
            {owner && (
              <label>
                {['cancel', 'hold', 'reject', 'request_refund'].includes(action)
                  ? copy('Reason visible to customer')
                  : copy('Internal verification note')}
                <textarea
                  name="reason"
                  placeholder={verifying ? copy('How did you verify this transfer?') : copy('Add a reason')}
                  required
                  minLength={4}
                  maxLength={500}
                  rows={2}
                />
              </label>
            )}
            {verifying && (
              <small className="private-hint">
                <LockKeyhole size={14} />
                {copy('Reference and note are private to the workshop.')}
              </small>
            )}
          </div>
        </div>
        <footer className="payment-form-footer">
          {(error || stale) && (
            <p role="alert">{stale ? copy('This order changed. Close and review it again.') : copy(error)}</p>
          )}
          <div className="payment-buttons">
            <Button variant="ghost" disabled={busy} onClick={close}>
              {changed || stale ? copy('Close') : copy('Go back')}
            </Button>
            <Button
              type="submit"
              className={danger ? 'q-danger' : ''}
              disabled={busy || stale || changed || awaitingProof}
            >
              {!busy && verifying && <ShieldCheck size={17} />}
              {!busy && uploading && <Send size={16} />}
              {busy
                ? copy('Recording…')
                : action === 'submit_evidence'
                  ? copy('Send for review')
                  : action === 'verify'
                    ? copy('Confirm payment')
                    : copy('Confirm')}
            </Button>
          </div>
        </footer>
      </form>
    </dialog>
  )
}
