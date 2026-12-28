import { useCopy } from '../../i18n/language'
import { ArrowUpRight, Clock3, LockKeyhole, Paperclip } from 'lucide-react'
import { Link } from 'react-router-dom'
import { date, price, numberFor, stageName, type Doc, type Review, type Schema } from './shared'

const actions: Record<string, string> = {
  clarify: 'Workshop asked for details',
  reject: 'Workshop declined the request',
  reply: 'Customer replied',
  request_change: 'Customer requested clarification',
  created: 'Draft prepared',
  updated: 'Draft updated',
  published: 'Quotation issued',
  reissued: 'New quotation issued',
  expired: 'Quotation expired',
  declined: 'Customer declined',
  accepted: 'Customer accepted',
}

export function Timeline({ review }: { review: Review }) {
  const copy = useCopy()

  return (
    <section className="q-panel q-pad">
      <h2>{copy('Activity')}</h2>
      <ol className="q-history">
        {review.history.map((e) => (
          <li key={e.sequence}>
            <b>
              {copy(actions[e.action] ?? e.action)}
              {e.version ? ' · v' + e.version : ''}
            </b>
            <small>{date(e.created_at)}</small>
            {e.message && <p>{e.message}</p>}
          </li>
        ))}
        <li>
          <b>{copy('Request submitted')}</b>
          <small>{date(review.item.submitted_at)}</small>
        </li>
      </ol>
    </section>
  )
}

export function Summary({ review, owner }: { review: Review; owner: boolean }) {
  const copy = useCopy()

  const { item } = review
  const requestPath =
    (owner ? '/owner' : '/app') +
    (item.stage === 'design' ? '/design-requests/' : '/requests/') +
    item.request_id
  return (
    <section className="q-panel q-pad q-stack">
      <div className="q-between">
        <h2>{copy('Request summary')}</h2>
        <small>#{numberFor(item.request_id)}</small>
      </div>
      <div>
        <b>
          {item.customer}
          {'username' in review && review.username ? ' · @' + review.username : ''}
        </b>
        <p>
          {copy(stageName(item))} · {date(item.submitted_at)}
        </p>
      </div>
      {review.requirements.map((r, i) => (
        <div key={i} className="q-requirement">
          <b>
            {r.quantity} × {r.description}
          </b>
          <p>{r.details}</p>
          {r.special && (
            <p>
              <strong>{copy('Special requirements')}</strong>
              <br />
              {r.special}
            </p>
          )}
        </div>
      ))}
      {review.customer_notes && <p>{review.customer_notes}</p>}
      {review.fulfillment && (
        <p>
          {copy('Delivery ·')} {review.fulfillment}
        </p>
      )}
      <Link to={requestPath} className="q-link">
        <Paperclip size={17} />{' '}
        {item.stage === 'design' ? copy('Brief, references & scope') : copy('Files, settings & analysis')}
        <ArrowUpRight size={16} />
      </Link>
    </section>
  )
}

export function Costs({ review }: { review: Schema['OwnerReview'] }) {
  const copy = useCopy()

  const { estimate: e, item } = review
  const path = (item.stage === 'design' ? '/owner/design-requests/' : '/owner/requests/') + item.request_id
  return (
    <section className="q-panel q-pad q-stack">
      <div className="q-between">
        <h2>{copy('Cost review')}</h2>
        <span className="q-private">
          <LockKeyhole size={14} /> {copy('Owner only')}
        </span>
      </div>
      {e && (
        <>
          <div>
            <strong className="q-amount">
              {e.estimated_total ? price(e.estimated_total, e.currency_code) : copy('Price unavailable')}
            </strong>
            <p>
              {copy('Estimate #')}
              {e.number} {copy('· Policy v')}
              {e.policy_version} {copy('· Request r')}
              {review.revision}
            </p>
            <p>
              {copy('Valid until')} {date(e.expires_at)}
            </p>
          </div>
          <details>
            <summary>{copy('Cost breakdown & checks')}</summary>
            {e.lines.map((l) => (
              <div key={l.position} className="q-between q-cost">
                <span>{copy(l.component_code.replaceAll('_', ' '))}</span>
                <b>{l.amount ? price(l.amount, e.currency_code) : copy('Unknown')}</b>
              </div>
            ))}
            {e.eligibility_rules
              .filter((r) => r.result !== 'pass')
              .map((r, i) => (
                <p key={i}>
                  <b>{copy(r.code.replaceAll('_', ' '))}</b> · {r.detail}
                </p>
              ))}
            <small>
              {copy('Specification ·')} {review.spec_sha256}
            </small>
          </details>
        </>
      )}
      {!review.can_prepare && (
        <p className="q-notice">
          {!e
            ? copy('Calculate an estimate before preparing a draft.')
            : !e.current
              ? copy('Refresh the estimate to use the latest specification and pricing.')
              : item.stage === 'design'
                ? copy('Check scope agreement and pricing inputs.')
                : copy('Resolve missing costs and analysis before quoting.')}
        </p>
      )}
      <Link className="q-link" to={path}>
        {e ? copy('Review pricing inputs') : copy('Set up estimate')}
        <ArrowUpRight size={16} />
      </Link>
    </section>
  )
}

export function Paper({ doc }: { doc: Doc }) {
  const copy = useCopy()

  const money = (amount: string) => price(amount, doc.currency_code)
  return (
    <article className="q-panel q-paper">
      <header className="q-between">
        <div>
          <div className="q-brand">
            <img src="/studio/mark.svg" alt="" width="26" height="27" />
            3DPS
          </div>
          <p>{copy('Print & design studio')}</p>
        </div>
        <div className="q-number">
          <b>Q-{numberFor(doc.id)}</b>
          <p>
            {copy('Version')} {doc.version}
          </p>
        </div>
      </header>
      <div className="q-pad q-stack">
        <div>
          <div className="eyebrow">
            {doc.status === 'draft' ? copy('Draft total') : copy('Quotation total')}
          </div>
          <div className="q-amount">{money(doc.total)}</div>
        </div>
        {doc.issued_at && doc.expires_at && (
          <div className="q-dates">
            <div>
              {copy('Issued')}
              <b>{date(doc.issued_at)}</b>
            </div>
            <div>
              {copy('Valid until')}
              <b>{date(doc.expires_at)}</b>
            </div>
          </div>
        )}
        <div>
          <div className="q-between q-columns">
            <span>{copy('Service · Qty × unit price')}</span>
            <span>{copy('Amount')}</span>
          </div>
          {doc.lines.map((l, index) => (
            <div className="q-between q-line" key={index}>
              <div>
                <strong>{l.description}</strong>
                <p>
                  {l.quantity} × {money(l.unit_price)}
                </p>
              </div>
              <b>{money(l.subtotal)}</b>
            </div>
          ))}
          <div className="q-between q-total">
            <b>{copy('Total')}</b>
            <strong>{money(doc.total)}</strong>
          </div>
        </div>
        {doc.deliverables && (
          <div>
            <b>{copy('Included in the scope')}</b>
            <p>{doc.deliverables}</p>
          </div>
        )}
        {doc.notes && (
          <div>
            <b>{copy('Workshop notes')}</b>
            <p>{doc.notes}</p>
          </div>
        )}
        {doc.print_seconds && (
          <p className="q-clock">
            <Clock3 size={18} /> {copy('About')} {Math.ceil(doc.print_seconds / 60)}{' '}
            {copy('min of simulated printing. Delivery time is separate.')}
          </p>
        )}
        <p className="q-terms">
          {copy(
            'Simulation offer for this request only. Acceptance records your decision. No order, payment or production will start. After expiry, a new version is required.',
          )}
        </p>
        {'internal_notes' in doc && doc.internal_notes && (
          <div className="q-notice">
            <b>{copy('Private owner notes')}</b>
            <p>{doc.internal_notes}</p>
          </div>
        )}
      </div>
    </article>
  )
}
