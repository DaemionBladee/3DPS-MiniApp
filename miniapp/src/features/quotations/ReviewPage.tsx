import { Status } from './Status'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, CheckCircle2, RefreshCw, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Button } from '../../components/ui/Button'
import { ErrorState, LoadingState } from '../../components/ui/States'
import { ApiError, apiRequest } from '../../lib/api/client'
import type { AuthResponse } from '../auth/context'
import { Costs, Paper, Summary, Timeline } from './Documents'
import { Editor } from './Editor'
import { date, price, stageName, type Action, type Command, type Review, type Schema } from './shared'

const decisions = {
  clarify: [
    'Request clarification',
    'Ask about the existing requirements. Changes to files or specifications need a new request.',
    'Question for the customer',
  ],
  reject: [
    'Reject request',
    'This closes the review. The customer will see your reason.',
    'Reason for rejection',
  ],
  publish: [
    'Publish quotation',
    'The customer will receive this version. To change terms later, you must issue a new version.',
    '',
  ],
  revise: [
    'Revise quotation',
    'This withdraws the current offer immediately and creates a new draft from the latest estimate.',
    '',
  ],
  accept: [
    'Accept quotation',
    'Record acceptance of this simulation offer. This creates a test order. No real money is collected and no work begins.',
    '',
  ],
  decline: [
    'Decline quotation',
    'This closes the offer. You’ll need a new request if you change your mind.',
    'Reason (optional)',
  ],
  request_change: [
    'Ask a question',
    'This withdraws the offer for review. Wait for a new version before accepting.',
    'Question for the workshop',
  ],
  reply: [
    'Send reply',
    'Your reply returns this request to the workshop for review.',
    'Reply to the workshop',
  ],
} as const
type Decision = keyof typeof decisions
const success: Record<Action, string> = {
  approve: 'Draft prepared',
  save: 'Draft saved',
  publish: 'Quotation published',
  revise: 'New draft prepared',
  accept: 'Acceptance recorded',
  decline: 'Quotation declined',
  request_change: 'Question sent',
  reply: 'Reply sent',
  clarify: 'Clarification requested',
  reject: 'Request rejected',
}
const changedMessage = 'This version has changed. Close and review the latest details before continuing.'
const errors: Record<string, string> = {
  adjustment_reason: 'Explain the price adjustment in internal notes.',
  invalid_total: 'Check line prices and the policy rounding step.',
  estimate_changed: 'The estimate has changed. Review the latest pricing.',
  quotation_expired: 'The quotation expired. Close to see its status.',
  quotation_changed: changedMessage,
}

function isOwnerReview(review: Review): review is Schema['OwnerReview'] {
  return 'estimate' in review
}

function changed(previous: Review, latest: Review) {
  return (
    previous.sequence !== latest.sequence ||
    previous.item.version !== latest.item.version ||
    previous.can_accept !== latest.can_accept ||
    (isOwnerReview(previous) &&
      isOwnerReview(latest) &&
      (previous.estimate?.id !== latest.estimate?.id || previous.can_prepare !== latest.can_prepare))
  )
}

function Confirm({
  decision,
  stale,
  review,
  submit,
  busy,
  error,
  close,
}: {
  decision: Decision
  stale: boolean
  review: Review
  submit: (body: Command) => Promise<void>
  busy: boolean
  error: string
  close: () => void
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const [text, setText] = useState('')
  const [title, body, label] = decisions[decision]
  const confirm: Record<Decision, string> = {
    accept: 'Confirm acceptance',
    decline: 'Confirm decline',
    reject: 'Confirm rejection',
    publish: 'Confirm publication',
    revise: 'Confirm revision',
    clarify: 'Send message',
    reply: 'Send message',
    request_change: 'Send message',
  }
  const doc = review.documents[0]
  useEffect(() => {
    ref.current?.showModal()
  }, [])
  return (
    <dialog
      className="sheet quotes"
      ref={ref}
      onClose={close}
      aria-labelledby="confirm-quote"
      onCancel={(e) => {
        if (busy) e.preventDefault()
      }}
    >
      <form
        className="q-stack"
        onSubmit={(e) => {
          e.preventDefault()
          const guard = { version: review.item.version, sequence: review.sequence }
          switch (decision) {
            case 'reject':
            case 'clarify':
            case 'request_change':
            case 'reply':
              void submit({ ...guard, action: decision, message: text.trim() })
              break
            case 'decline':
              void submit({ ...guard, action: decision, message: text.trim() || null })
              break
            case 'revise':
              if (isOwnerReview(review) && review.estimate)
                void submit({ ...guard, action: 'revise', estimate_id: review.estimate.id })
              break
            default:
              void submit({ ...guard, action: decision })
          }
        }}
      >
        <div className="q-between">
          <h2 id="confirm-quote">{title}</h2>
          <button
            type="button"
            className="icon-button"
            aria-label="Dismiss dialog"
            disabled={busy}
            onClick={close}
          >
            <X size={17} />
          </button>
        </div>
        {doc && ['publish', 'revise', 'accept', 'decline', 'request_change'].includes(decision) && (
          <div className="q-notice">
            <b>Simulation offer · Version {doc.version}</b>
            <div className="q-amount">{price(doc.total, doc.currency_code)}</div>
            {doc.expires_at && <p>Valid until {date(doc.expires_at)}</p>}
          </div>
        )}
        <p>{body}</p>
        {label && (
          <label>
            {label}
            <textarea
              rows={4}
              maxLength={500}
              required={decision !== 'decline'}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
            <small aria-hidden="true">{text.length} / 500</small>
          </label>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="q-actions">
          <Button
            type="submit"
            className={decision === 'reject' || decision === 'decline' ? 'q-danger' : ''}
            disabled={busy || stale || !!(label && decision !== 'decline' && !text.trim())}
          >
            {busy ? 'Sending…' : confirm[decision]}
          </Button>
          <Button variant="ghost" disabled={busy} onClick={close}>
            {stale ? 'Close' : 'Cancel'}
          </Button>
        </div>
      </form>
    </dialog>
  )
}

function Guidance({ review, owner }: { review: Review; owner: boolean }) {
  const state = review.item.status
  const doc = review.documents[0]
  switch (state) {
    case 'clarification_requested':
      return <p>{owner ? 'Waiting for the customer to reply.' : 'The workshop needs your reply.'}</p>
    case 'changes_requested':
      return (
        <p>
          {owner
            ? 'Review the question before preparing a replacement.'
            : 'The workshop will review your question. The previous version is closed.'}
        </p>
      )
    case 'draft':
      return (
        <p>
          Private draft · Valid for up to {doc?.validity_minutes} minutes after publication, limited by
          estimate expiry and midnight UTC.
        </p>
      )
    case 'pending_review':
      return (
        <p>
          {owner
            ? 'Check the requirements and pricing before proceeding.'
            : 'The workshop is reviewing your request. We’ll update you here.'}
        </p>
      )
    case 'expired':
      return (
        <p>
          This version has expired.{' '}
          {owner ? 'Check the estimate before reissuing.' : 'Only a new version can be accepted.'}
        </p>
      )
    case 'accepted':
      return (
        <p>
          Accepted {doc?.accepted_at && date(doc.accepted_at)}. Only a simulation order can use this
          acceptance.
        </p>
      )
    case 'rejected':
      return <p>This review is closed. {doc?.rejected_at && 'Declined ' + date(doc.rejected_at) + '.'}</p>
    case 'issued':
      return (
        <p>
          {!review.can_accept
            ? 'Pricing or scope has changed. A revised quotation is required.'
            : owner
              ? 'Waiting for the customer’s decision.'
              : 'Review the breakdown and terms before you decide.'}
        </p>
      )
  }
}

export function ReviewPage({ id, owner, session }: { id: string; owner: boolean; session: AuthResponse }) {
  const path = `/${owner ? 'owner/' : ''}quotations/${id}` as const
  const cache = useQueryClient()
  const query = useQuery({
    queryKey: ['quotations', session.user.id, path],
    queryFn: ({ signal }) => apiRequest<Review>(path, { signal }),
    staleTime: 0,
  })
  // Never rebind an open confirmation or unsaved lines to a refreshed concurrency guard.
  const [interaction, setInteraction] = useState<{
    action: Decision | 'edit'
    review: Review
    conflict?: boolean
  } | null>(null)
  const review = interaction?.review ?? query.data
  const editing = interaction?.action === 'edit'
  const decision = interaction && interaction.action !== 'edit' ? interaction.action : null
  const [busy, setBusy] = useState(false)
  const [failure, fail] = useState('')
  const stale = !!(
    interaction &&
    (interaction.conflict || (query.data && changed(interaction.review, query.data)))
  )
  const error = stale && !interaction?.conflict ? changedMessage : failure
  const [notice, notify] = useState('')
  const pending = useRef<{ payload: string; key: string } | null>(null)
  const sending = useRef(false)
  const doc = review?.documents[0]
  const { refetch } = query

  function close() {
    setInteraction(null)
    fail('')
  }

  useEffect(() => {
    if (!review || review.item.status !== 'issued' || !doc?.expires_at) return
    const timeout = setTimeout(
      () => {
        close()
        void refetch()
      },
      Math.max(500, Date.parse(doc.expires_at) - Date.parse(review.server_time) + 200),
    )
    return () => clearTimeout(timeout)
  }, [review, doc, refetch])
  async function submit(body: Command) {
    if (sending.current || stale) return
    sending.current = true
    setBusy(true)
    fail('')
    notify('')
    const payload = JSON.stringify(body)
    try {
      if (pending.current?.payload !== payload) pending.current = { payload, key: crypto.randomUUID() }
      await apiRequest<Schema['Receipt']>(path, {
        method: 'POST',
        body: payload,
        csrfToken: session.csrf_token,
        idempotencyKey: pending.current.key,
      })
      pending.current = null
      close()
      notify(success[body.action])
      await cache.invalidateQueries({ queryKey: ['quotations'] })
      window.scrollTo(0, 0)
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 409) {
        setInteraction((active) => active && { ...active, conflict: true })
        await refetch()
      }
      fail(
        reason instanceof ApiError
          ? (errors[reason.code] ?? reason.message)
          : 'Connection interrupted. Retry to confirm the result.',
      )
    } finally {
      sending.current = false
      setBusy(false)
    }
  }
  const back = (
    <Link className="print-back" to={owner ? '/owner/quotations' : '/app/quotations'}>
      <ArrowLeft /> Quotations
    </Link>
  )
  if (query.isPending) return <LoadingState label="Opening review…" />
  if (query.isError || !review)
    return (
      <>
        {back}
        {notice && <p role="status">{notice}</p>}
        <ErrorState
          title="Review unavailable"
          description="Check your connection and access to this request."
          onRetry={() => void refetch()}
        />
      </>
    )
  const { item } = review
  const state = item.status
  const editable = isOwnerReview(review) && review.can_prepare && !busy
  const active =
    (doc && ['draft', 'issued', 'accepted', 'expired'].includes(state)) || doc?.status === 'test_declined'
  const past = review.documents.slice(active ? 1 : 0)
  const message = review.history[0]?.message ? review.history[0] : null
  const offer = !owner && state === 'issued'
  function open(action: Decision | 'edit') {
    fail('')
    notify('')
    if (review) setInteraction({ action, review })
  }
  const controls = (
    <div className="q-actions">
      {isOwnerReview(review) ? (
        <>
          {['pending_review', 'expired', 'changes_requested'].includes(state) && (
            <>
              <Button
                disabled={!editable}
                onClick={() => {
                  if (review.estimate)
                    void submit({
                      action: 'approve',
                      sequence: review.sequence,
                      version: item.version,
                      estimate_id: review.estimate.id,
                    })
                }}
              >
                {busy ? 'Preparing…' : item.version ? 'Prepare new version' : 'Approve & draft'}
              </Button>
              <Button variant="secondary" disabled={busy} onClick={() => open('clarify')}>
                Ask customer
              </Button>
              <Button variant="ghost" className="q-critical" disabled={busy} onClick={() => open('reject')}>
                Reject request
              </Button>
            </>
          )}
          {state === 'issued' && (
            <Button disabled={!editable} onClick={() => open('revise')}>
              Revise quotation
            </Button>
          )}
          {state === 'draft' && !editing && (
            <>
              <Button
                disabled={!editable || doc?.estimate_id !== review.estimate?.id}
                onClick={() => open('publish')}
              >
                Publish quotation
              </Button>
              <Button variant="secondary" disabled={busy} onClick={() => open('edit')}>
                Edit draft
              </Button>
            </>
          )}
        </>
      ) : (
        <>
          {state === 'clarification_requested' && (
            <Button disabled={busy} onClick={() => open('reply')}>
              Reply to workshop
            </Button>
          )}
          {state === 'issued' && (
            <>
              <Button disabled={busy || !review.can_accept} onClick={() => open('accept')}>
                Accept quotation
              </Button>
              <Button variant="secondary" disabled={busy} onClick={() => open('request_change')}>
                Ask a question
              </Button>
              <Button variant="ghost" className="q-critical" disabled={busy} onClick={() => open('decline')}>
                Decline
              </Button>
            </>
          )}
        </>
      )}
    </div>
  )
  return (
    <section className="quotes q-stack">
      <div className="q-between">
        {back}
        <button
          className="icon-button"
          aria-label="Refresh quotation"
          disabled={editing || busy || query.isFetching}
          onClick={() => {
            fail('')
            notify('')
            void refetch()
          }}
        >
          <RefreshCw size={17} />
        </button>
      </div>
      <header>
        <div className="eyebrow">
          {stageName(item)} · Simulation {item.version ? ' / v' + item.version : ''}
        </div>
        <h1>{item.title}</h1>
        <Link className="q-link" to={(owner ? '/owner' : '/app') + '/support/' + id}>
          Quotation support
        </Link>
      </header>
      {notice && (
        <div role="status" className="q-success">
          <CheckCircle2 size={18} />
          {notice}
        </div>
      )}
      {error && !decision && !editing && <p role="alert">{error}</p>}
      <div className="q-layout">
        <div className="q-stack">
          <section className={offer ? 'q-strip q-stack' : 'q-panel q-pad q-stack'}>
            <div className="q-between">
              <Status state={state} owner={owner} />
              {state === 'issued' && doc?.expires_at && <strong>Until {date(doc.expires_at)}</strong>}
            </div>
            {!offer || !review.can_accept ? <Guidance review={review} owner={owner} /> : null}
            {state === 'draft' &&
              isOwnerReview(review) &&
              review.can_prepare &&
              doc?.estimate_id !== review.estimate?.id && (
                <p className="q-notice">
                  The estimate changed. Review the costs and save your draft again to confirm its prices.
                </p>
              )}
            {message && (
              <div className="q-notice">
                <b>
                  {['clarify', 'reject'].includes(message.action) ? 'Workshop' : 'Customer'} ·{' '}
                  {date(message.created_at)}
                </b>
                <p>{message.message}</p>
              </div>
            )}
            {state === 'accepted' && doc && (review.order_exists || !owner) && (
              <Link
                className="button button--primary"
                to={
                  (owner ? '/owner' : '/app') +
                  '/orders/' +
                  id +
                  (review.order_exists ? '' : '/payment?offer=' + doc.id)
                }
              >
                {review.order_exists ? 'View order' : 'Prepare test order'}
              </Link>
            )}
            {!editing && !offer && controls}
          </section>
          {editing && isOwnerReview(review) && review.documents[0] ? (
            <>
              <Editor
                doc={review.documents[0]}
                review={review}
                submit={submit}
                busy={busy}
                stale={stale}
                onCancel={close}
              />
              {error && <p role="alert">{error}</p>}
            </>
          ) : active && doc ? (
            <Paper doc={doc} />
          ) : null}
          {!active && <Summary owner={owner} review={review} />}
          {offer && (
            <section className="q-panel q-pad q-stack">
              <h2>Your decision</h2>
              {controls}
            </section>
          )}
          {past.map((old) => (
            <details className="q-panel q-pad" key={old.id}>
              <summary>
                Version {old.version} · {old.status.replace('test_', '')} ·{' '}
                {price(old.total, old.currency_code)}
              </summary>
              <Paper doc={old} />
            </details>
          ))}
        </div>
        <aside className="q-stack">
          {active && <Summary owner={owner} review={review} />}
          {isOwnerReview(review) && <Costs review={review} />}
          <Timeline review={review} />
        </aside>
      </div>
      {decision && (
        <Confirm
          decision={decision}
          review={review}
          busy={busy}
          submit={submit}
          stale={stale}
          close={close}
          error={error}
        />
      )}
    </section>
  )
}
