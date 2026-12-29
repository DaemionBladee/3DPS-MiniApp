import { useListLimit } from '../../components/layout/useListLimit'
import { useCopy } from '../../i18n/language'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowLeft,
  ArrowRight,
  Box,
  UploadCloud,
  History,
  FileText,
  FlaskConical,
  ChevronRight,
  ClipboardList,
  Download,
  PenTool,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react'
import { useEffect, useState, useRef } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Button } from '../../components/ui/Button'
import { ErrorState, LoadingState } from '../../components/ui/States'
import { ApiError, apiDownload, apiRequest } from '../../lib/api/client'
import type { components } from '../../lib/api/schema'
import { period } from '../../lib/datetime'
import { useAuth, type AuthResponse } from '../auth/context'
import { date, numberFor, price } from '../quotations/shared'
import { actionName, guidance, history, status, total, type Action, type Row, type Order } from './workflow'
import { AccountSettings, BankDetails, Recipient } from './BankAccount'
import { ReceiptPreview } from './Screenshot'
import { Badge, PaymentOverview } from './PaymentOverview'
import { Tracker } from '../production/Tracker'
import { PaymentDialog } from './PaymentDialog'
import '../quotations/quotations.css'
import './orders.css'
import './payment-form.css'

type Props = { owner: boolean; session: AuthResponse }
const base = (owner: boolean) => (owner ? '/owner/orders' : '/orders')
const home = (owner: boolean) => (owner ? '/owner' : '/app')
const stage = (o: Row) => (o.stage === 'design' ? 'Design' : 'Printing')
function List({ owner, session }: Props) {
  const copy = useCopy()

  const priority = owner ? 'payment_under_review' : 'awaiting_payment'
  const [filter, setFilter] = useState('')
  const limit = useListLimit('orders')
  const [offset, setOffset] = useState(0)
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  if (filter) params.set('status', filter)
  const query = useQuery({
    queryKey: ['orders', session.user.id, owner, filter, offset, limit],
    queryFn: ({ signal }) =>
      apiRequest<components['schemas']['Orders']>(`${base(owner)}?${params.toString()}`, { signal }),
    staleTime: 0,
  })
  const data = query.data
  return (
    <section className="tab-list quotes q-stack orders">
      <header className="order-list-title">
        <div className="eyebrow">
          {owner ? copy('Workshop') : copy('My studio')} {copy('· Simulation')}
        </div>
        <div className="q-between">
          <h1>{owner ? copy('Orders & payments') : copy('My orders')}</h1>
          <div className="q-between">
            {owner && <AccountSettings csrf={session.csrf_token} user={session.user.id} />}
            <button
              className="icon-button"
              aria-label={copy('Refresh orders')}
              disabled={query.isFetching}
              onClick={() => void query.refetch()}
            >
              <RefreshCw />
            </button>
          </div>
        </div>
        <p>
          {owner
            ? copy('Review customer transfers against your bank statement.')
            : copy('Find transfer details, submit a screenshot and track your payment.')}
        </p>
      </header>
      <section className="q-panel payment-queue">
        <div className="order-filter q-between">
          <button
            className="priority-toggle"
            aria-pressed={filter === priority}
            onClick={() => {
              setFilter(filter === priority ? '' : priority)
              setOffset(0)
            }}
          >
            <ClipboardList size={16} />
            {owner ? copy('Needs review') : copy('Awaiting payment')}
          </button>
          <select
            aria-label={copy('Filter orders by status')}
            value={filter}
            onChange={(e) => {
              setFilter(e.target.value)
              setOffset(0)
            }}
          >
            <option value="">{copy('All statuses')}</option>
            {Object.entries(status).map(([key, value]) => (
              <option key={key} value={key}>
                {copy(value)}
              </option>
            ))}
          </select>
        </div>
        {query.isPending ? (
          <LoadingState label={copy('Loading orders…')} />
        ) : query.isError ? (
          <ErrorState
            title={copy('Orders unavailable')}
            description={copy('Check your connection and try again.')}
            onRetry={() => void query.refetch()}
          />
        ) : data?.items.length ? (
          <>
            <div className="order-columns" aria-hidden="true">
              <span>{copy('Order')}</span>
              <span>{copy('Payment status')}</span>
              <span>{copy('Amount')}</span>
            </div>
            {data.items.map((o) => {
              const Icon = o.stage === 'design' ? PenTool : Box
              return (
                <Link className="order-row" key={o.order_id} to={home(owner) + '/orders/' + o.order_id}>
                  <span className={'q-icon ' + o.stage}>
                    <Icon size={20} />
                  </span>
                  <div className="order-name">
                    <strong>{o.title}</strong>
                    <small>
                      {owner ? o.customer + ' · ' : ''}
                      {copy(stage(o))} · #{numberFor(o.order_id)} · {date(o.updated_at)}
                    </small>
                  </div>
                  <Badge order={o} />
                  <b>{total(o)}</b>
                  <ChevronRight size={18} />
                </Link>
              )
            })}
          </>
        ) : (
          <div className="feedback-state">
            <ClipboardList />
            <h2>{filter ? copy('No matching orders') : copy('No orders yet')}</h2>
            <p>{filter ? copy('Try another status.') : copy('Accepted quotations will appear here.')}</p>
            <Link className="q-link" to={home(owner) + '/quotations'}>
              {copy('View quotations')} <ArrowRight size={16} />
            </Link>
          </div>
        )}
        {(offset > 0 || data?.more) && (
          <footer className="q-between">
            <Button
              variant="secondary"
              disabled={!offset}
              onClick={() => setOffset(Math.max(0, offset - limit))}
            >
              {copy('Previous')}
            </Button>
            <Button disabled={!data?.more} onClick={() => setOffset(offset + limit)}>
              {copy('Next')}
            </Button>
          </footer>
        )}
      </section>
    </section>
  )
}

function Legacy({ id, offer, session }: { id: string; offer: string; session: AuthResponse }) {
  const copy = useCopy()

  const navigate = useNavigate()
  const key = useRef('')
  const [busy, setBusy] = useState(false)
  const [error, fail] = useState('')
  async function prepare() {
    setBusy(true)
    try {
      key.current ||= crypto.randomUUID()
      await apiRequest(`/orders/${id}/checkout`, {
        method: 'POST',
        body: JSON.stringify({ action: 'create', quotation_id: offer, version: 0 }),
        csrfToken: session.csrf_token,
        idempotencyKey: key.current,
      })
      void navigate('/app/orders/' + id, { replace: true })
    } catch {
      fail('This offer is no longer available. Review the quotation for the latest status.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="quotes q-stack q-panel q-pad">
      <h1>{copy('Prepare test order')}</h1>
      <p>
        {copy('We’ll check that this previously accepted offer is still valid. No payment will be taken.')}
      </p>
      {error && <p role="alert">{copy(error)}</p>}
      <Button disabled={busy} onClick={() => void prepare()}>
        {copy('Create test order')}
      </Button>
      <Link to={'/app/quotations/' + id}>{copy('Return to quotation')}</Link>
    </section>
  )
}

function Detail({ id, owner, session }: Props & { id: string }) {
  const copy = useCopy()

  const [params] = useSearchParams()
  const cache = useQueryClient()
  const query = useQuery({
    queryKey: ['orders', session.user.id, owner, id],
    queryFn: ({ signal }) => apiRequest<Order>(`${base(owner)}/${id}`, { signal }),
    staleTime: 0,
  })
  const { data: o, refetch } = query
  const [sheet, setSheet] = useState<{ order: Order; action: Action } | null>(null)
  const [downloadError, fail] = useState('')
  useEffect(() => {
    if (!o || o.status !== 'awaiting_payment') return
    const until = Math.min(
      Date.parse(o.due_at),
      o.hold_until && o.hold === 'held' ? Date.parse(o.hold_until) : Infinity,
    )
    const ms = until - Date.parse(o.server_time)
    if (ms <= 0) return
    const timer = setTimeout(() => void refetch(), ms + 150)
    return () => clearTimeout(timer)
  }, [o, refetch])
  const back = (
    <Link className="print-back" to={home(owner) + '/orders'}>
      <ArrowLeft /> {copy('Orders')}
    </Link>
  )
  if (query.isPending) return <LoadingState label={copy('Opening order…')} />
  const offer = params.get('offer')
  if (!owner && offer && query.error instanceof ApiError && query.error.status === 404)
    return <Legacy id={id} offer={offer} session={session} />
  if (!o || query.isError)
    return (
      <>
        {back}
        <ErrorState
          title={copy('Order unavailable')}
          description={copy('Check your access or return to your orders.')}
          onRetry={() => void refetch()}
        />
      </>
    )
  const reason = o.history[0]?.reason
  const design = o.stage === 'design'
  const stale = sheet && (sheet.order.version !== o.version || !o.actions.includes(sheet.action))
  async function done() {
    setSheet(null)
    await cache.invalidateQueries({ queryKey: ['orders'] })
    await cache.invalidateQueries({ queryKey: ['quotations'] })
    document.getElementById('main-content')?.scrollTo?.(0, 0)
  }
  return (
    <section className="quotes orders q-stack">
      <div className="q-between">
        {back}
        <button
          aria-label={copy('Refresh order')}
          className="icon-button"
          disabled={query.isFetching}
          onClick={() => {
            void refetch()
          }}
        >
          <RefreshCw />
        </button>
      </div>
      <header className="payment-heading">
        <div className="eyebrow">
          {copy(stage(o))} {copy('· Order #')}
          {numberFor(id)}
        </div>
        <h1>{o.title}</h1>
        <div className="payment-context">
          <span>
            {copy('Project #')}
            {numberFor(o.project_id)}
          </span>
          <span>
            <FlaskConical size={14} />
            {copy('Simulation · No real funds')}
          </span>
        </div>
      </header>
      <div className="q-layout payment-layout">
        <section className="q-panel payment-focus">
          <PaymentOverview order={o} owner={owner} />
          <div className="payment-body q-stack">
            {o.progress ? (
              <Tracker p={o.progress} id={o.order_id} owner={owner} />
            ) : (
              <p aria-live="polite">{copy(guidance(o, owner))}</p>
            )}
            {reason &&
              ['reject', 'hold', 'cancel', 'request_refund'].includes(o.history[0]?.action ?? '') && (
                <p className="q-notice">{reason}</p>
              )}
            {o.bank_account &&
              (owner ? <Recipient account={o.bank_account} /> : <BankDetails account={o.bank_account} />)}
            {owner && !o.bank_configured && o.currency === 'MMK' && (
              <AccountSettings csrf={session.csrf_token} user={session.user.id} />
            )}
            <dl className="order-summary">
              {!design && !o.progress && (
                <div>
                  <dt>{copy('Filament & printer time')}</dt>
                  <dd>
                    {o.hold === 'held' && o.hold_until
                      ? copy('Until ') + date(o.hold_until)
                      : o.hold === 'firm'
                        ? o.status === 'on_hold'
                          ? copy('Filament held · time pending')
                          : copy('Reserved')
                        : o.hold === 'expired'
                          ? copy('Expired')
                          : copy('No reservation')}
                  </dd>
                </div>
              )}
              {o.schedule_state && (
                <div>
                  <dt>{copy('Print schedule')}</dt>
                  <dd>
                    {o.schedule_state === 'queued'
                      ? copy('Queued · simulation')
                      : copy('Awaiting assignment')}
                  </dd>
                </div>
              )}
              {o.planned_start && o.planned_end && (
                <div>
                  <dt>{copy('Planned window')}</dt>
                  <dd>{period(o.planned_start, o.planned_end)}</dd>
                </div>
              )}
              {o.settlement_reference && (
                <div>
                  <dt>{copy('Settlement ID')}</dt>
                  <dd>{o.settlement_reference}</dd>
                </div>
              )}
              {o.refunded_at && (
                <div>
                  <dt>{copy('Refund recorded')}</dt>
                  <dd>{date(o.refunded_at)}</dd>
                </div>
              )}
            </dl>
            {owner && o.schedule_state === 'queued' && (
              <Link className="button button--primary" to={'/owner/work/' + id}>
                {copy('Open production')} <ArrowRight size={16} />
              </Link>
            )}
            {owner && !design && o.schedule_state && (
              <Link className="button button--secondary" to={'/owner/jobs/' + o.order_id}>
                {o.schedule_state === 'queued' ? copy('View schedule') : copy('Review assignment')}
                <ChevronRight size={17} />
              </Link>
            )}
            {o.has_receipt && (
              <div className="payment-proof">
                <div className="q-between">
                  <h3>
                    {o.status === 'awaiting_payment'
                      ? copy('Previous submission')
                      : copy('Proof of transfer')}
                  </h3>
                  {owner && (
                    <button
                      type="button"
                      className="q-link"
                      aria-label={copy('Download screenshot')}
                      onClick={() => {
                        fail('')
                        void apiDownload(
                          `/owner/orders/${id}/receipt?version=${o.version}`,
                          'transfer-proof.jpg',
                        ).catch(() => fail('Could not retrieve the receipt. Please retry.'))
                      }}
                    >
                      <Download size={16} /> {copy('Download')}
                    </button>
                  )}
                </div>
                <ReceiptPreview key={o.version} order={o} />
              </div>
            )}
            {downloadError && <p role="alert">{copy(downloadError)}</p>}
            {o.actions.length > 0 && (
              <div className="q-actions payment-actions">
                {o.actions.map((action, i) => (
                  <Button
                    key={action}
                    variant={i ? 'secondary' : 'primary'}
                    className={['cancel', 'reject', 'request_refund'].includes(action) ? 'q-critical' : ''}
                    onClick={() => {
                      setSheet({ order: o, action })
                    }}
                  >
                    {action === 'verify' && <ShieldCheck size={18} />}
                    {action === 'submit_evidence' && <UploadCloud size={18} />}
                    {copy(actionName(action, o))}
                  </Button>
                ))}
              </div>
            )}
            {design && o.status === 'confirmed' && (
              <Link className="q-link" to={home(owner) + '/design-requests/' + id}>
                {copy('Open design workspace')} <ArrowRight size={16} />
              </Link>
            )}
          </div>
        </section>
        <aside className="q-stack">
          <section className="q-panel q-pad q-stack">
            <div className="q-between">
              <h2 className="payment-caption">
                <FileText size={18} />
                {copy('Order summary')}
              </h2>
              <Link className="q-link" to={home(owner) + '/quotations/' + id}>
                {copy('Quotation v')}
                {o.quote_version}
              </Link>
            </div>
            {o.lines.map((l, i) => (
              <div className="q-between order-line" key={i}>
                <div>
                  {l.description}
                  <small>
                    {l.quantity} × {price(l.unit_price, o.currency)}
                  </small>
                </div>
                <b>{price(l.subtotal, o.currency)}</b>
              </div>
            ))}
            {o.notes && <p>{o.notes}</p>}
            <Link className="q-link" to={home(owner) + '/support/' + id}>
              {copy('Order support')} <ArrowRight size={16} />
            </Link>
          </section>
          <section className="q-panel q-pad">
            <h2 className="payment-caption">
              <History size={18} />
              {copy('Order activity')}
            </h2>
            <ol className="q-history">
              {o.history.map((event) => (
                <li key={event.version}>
                  <b>{copy(history[event.action] ?? event.action)}</b>
                  <small>{date(event.created_at)}</small>
                  {event.reason && <p>{event.reason}</p>}
                </li>
              ))}
            </ol>
          </section>
        </aside>
      </div>
      {sheet && (
        <PaymentDialog
          owner={owner}
          order={sheet.order}
          action={sheet.action}
          csrf={session.csrf_token}
          stale={!!stale}
          close={() => {
            setSheet(null)
            void refetch()
          }}
          done={done}
        />
      )}
    </section>
  )
}
export default function Orders({ owner }: { owner: boolean }) {
  const copy = useCopy()

  const { session } = useAuth()
  const { orderId } = useParams()
  if (!session)
    return (
      <ErrorState
        title={copy('Orders are private')}
        description={copy('Open 3DPS in Telegram to review your orders.')}
      />
    )
  return orderId ? (
    <Detail key={orderId} id={orderId} session={session} owner={owner} />
  ) : (
    <List session={session} owner={owner} />
  )
}
