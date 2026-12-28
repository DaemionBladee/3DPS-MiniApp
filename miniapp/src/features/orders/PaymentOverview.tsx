import { useCopy } from '../../i18n/language'
import { Check, CircleDollarSign, Clock3, Landmark, ShieldCheck } from 'lucide-react'
import { date } from '../quotations/shared'
import { status, total, type Order, type Row } from './workflow'

export function Badge({ order }: { order: Row }) {
  const copy = useCopy()

  return <span className={'order-status ' + order.status}>{copy(status[order.status])}</span>
}

function TransferProgress({ order }: { order: Order }) {
  const copy = useCopy()

  const current = order.status === 'confirmed' ? 2 : order.status === 'payment_under_review' ? 1 : 0
  return (
    <ol className="transfer-progress" aria-label={copy('Payment progress')}>
      {['Transfer', 'Review', 'Verified'].map((label, i) => (
        <li
          key={label}
          aria-current={current === i ? 'step' : undefined}
          className={i < current || current === 2 ? 'complete' : i === current ? 'current' : ''}
        >
          <span>{i < current || current === 2 ? <Check size={14} strokeWidth={3} /> : i + 1}</span>
          {copy(label)}
        </li>
      ))}
    </ol>
  )
}

export function PaymentOverview({ order: o, owner }: { order: Order; owner: boolean }) {
  const copy = useCopy()

  const active = o.currency === 'MMK'
  const pending = o.status === 'awaiting_payment'
  const reviewing = o.status === 'payment_under_review'
  const paid = o.status === 'confirmed'
  const Icon = paid ? ShieldCheck : active ? Landmark : CircleDollarSign
  const due = Date.parse(o.due_at) > Date.parse(o.server_time)
  const label =
    active && pending && due
      ? 'Amount due'
      : reviewing
        ? 'Expected amount'
        : paid
          ? 'Amount verified'
          : 'Order amount'
  return (
    <>
      <div className="transfer-hero">
        <div className="q-between">
          <div className="transfer-method">
            <Icon size={18} />
            {active ? copy('Bank transfer') : copy('Historical order')}
          </div>
          <Badge order={o} />
        </div>
        <div className="transfer-total">
          <span>{copy(label)}</span>
          <strong className="order-total">{total(o)}</strong>
        </div>
        <div className="transfer-meta">
          {owner && <span>{o.customer}</span>}
          {pending && active && (
            <span>
              <Clock3 size={14} />
              {due ? copy('Due') : copy('Expired')} {date(o.due_at)}
            </span>
          )}
          {o.credited_at && (
            <span>
              {copy('Credit recorded')} {date(o.credited_at)}
            </span>
          )}
          {!pending && !o.credited_at && (
            <span>
              {copy('Updated')} {date(o.updated_at)}
            </span>
          )}
        </div>
      </div>
      {!owner && active && ((pending && due) || reviewing || paid) && <TransferProgress order={o} />}
    </>
  )
}
