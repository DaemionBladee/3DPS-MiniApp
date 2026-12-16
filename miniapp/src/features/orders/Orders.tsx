import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowLeft,
  ArrowRight,
  Box,
  CheckCircle2,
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
import { useAuth, type AuthResponse } from '../auth/context'
import { date, numberFor, price } from '../quotations/shared'
import { actionName, guidance, history, status, total, type Action, type Row, type Order } from './workflow'
import { AccountSettings, BankDetails } from './BankAccount'
import { PaymentDialog } from './PaymentDialog'
import '../quotations/quotations.css'
import './orders.css'

type Props = { owner: boolean; session: AuthResponse }
const base = (owner: boolean) => (owner ? '/owner/orders' : '/orders')
const home = (owner: boolean) => (owner ? '/owner' : '/app')
const stage = (o: Row) => (o.stage === 'design' ? 'Design' : 'Printing')
function Badge({ order }: { order: Row }) {
  return <span className={'order-status ' + order.status}>{status[order.status]}</span>
}
function List({ owner, session }: Props) {
  const [filter, setFilter] = useState('')
  const [offset, setOffset] = useState(0)
  const params = new URLSearchParams({ offset: String(offset) })
  if (filter) params.set('status', filter)
  const query = useQuery({
    queryKey: ['orders', session.user.id, owner, filter, offset],
    queryFn: ({ signal }) =>
      apiRequest<components['schemas']['Orders']>(`${base(owner)}?${params.toString()}`, { signal }),
    staleTime: 0,
  })
  const data = query.data
  return (
    <section className="quotes q-stack orders">
      <header>
        <div className="eyebrow">{owner ? 'Workshop' : 'My studio'} · Simulation</div>
        <div className="q-between">
          <h1>{owner ? 'Orders & payments' : 'My orders'}</h1>
          <button
            className="icon-button"
            aria-label="Refresh orders"
            disabled={query.isFetching}
            onClick={() => void query.refetch()}
          >
            <RefreshCw />
          </button>
        </div>
        <p>
          {owner
            ? 'Set your bank details and check each transfer against your statement.'
            : 'Review bank details, attach a test screenshot and track manual approval.'}
        </p>
      </header>
      {owner && <AccountSettings csrf={session.csrf_token} user={session.user.id} />}
      <section className="q-panel">
        <div className="order-filter q-between">
          <b>{owner ? 'Payment review first' : 'Unpaid orders first'}</b>
          <select
            aria-label="Filter orders by status"
            value={filter}
            onChange={(e) => {
              setFilter(e.target.value)
              setOffset(0)
            }}
          >
            <option value="">All statuses</option>
            {Object.entries(status).map(([key, value]) => (
              <option key={key} value={key}>
                {value}
              </option>
            ))}
          </select>
        </div>
        {query.isPending ? (
          <LoadingState label="Loading orders…" />
        ) : query.isError ? (
          <ErrorState
            title="Orders unavailable"
            description="Check your connection and try again."
            onRetry={() => void query.refetch()}
          />
        ) : data?.items.length ? (
          data.items.map((o) => {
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
                    {stage(o)} · #{numberFor(o.order_id)}
                  </small>
                </div>
                <Badge order={o} />
                <b>{total(o)}</b>
                <ChevronRight size={18} />
              </Link>
            )
          })
        ) : (
          <div className="feedback-state">
            <ClipboardList />
            <h2>{filter ? 'No matching orders' : 'No orders yet'}</h2>
            <p>{filter ? 'Try another status.' : 'Accepted quotations will appear here.'}</p>
            <Link className="q-link" to={home(owner) + '/quotations'}>
              View quotations <ArrowRight size={16} />
            </Link>
          </div>
        )}
        {(offset > 0 || data?.more) && (
          <footer className="q-between">
            <Button variant="secondary" disabled={!offset} onClick={() => setOffset(offset - 20)}>
              Previous
            </Button>
            <Button disabled={!data?.more} onClick={() => setOffset(offset + 20)}>
              Next
            </Button>
          </footer>
        )}
      </section>
    </section>
  )
}

function Legacy({ id, offer, session }: { id: string; offer: string; session: AuthResponse }) {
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
      <h1>Prepare test order</h1>
      <p>We’ll check that this previously accepted offer is still valid. No payment will be taken.</p>
      {error && <p role="alert">{error}</p>}
      <Button disabled={busy} onClick={() => void prepare()}>
        Create test order
      </Button>
      <Link to={'/app/quotations/' + id}>Return to quotation</Link>
    </section>
  )
}

function Detail({ id, owner, session }: Props & { id: string }) {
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
  const [notice, notify] = useState('')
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
      <ArrowLeft /> Orders
    </Link>
  )
  if (query.isPending) return <LoadingState label="Opening order…" />
  const offer = params.get('offer')
  if (!owner && offer && query.error instanceof ApiError && query.error.status === 404)
    return <Legacy id={id} offer={offer} session={session} />
  if (!o || query.isError)
    return (
      <>
        {back}
        <ErrorState
          title="Order unavailable"
          description="Check your access or return to your orders."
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
    notify('Order updated')
    window.scrollTo(0, 0)
  }
  return (
    <section className="quotes orders q-stack">
      <div className="q-between">
        {back}
        <button
          aria-label="Refresh order"
          className="icon-button"
          disabled={query.isFetching}
          onClick={() => {
            notify('')
            void refetch()
          }}
        >
          <RefreshCw />
        </button>
      </div>
      <header>
        <div className="eyebrow">
          {stage(o)} · Test order #{numberFor(id)}
        </div>
        <h1>{o.title}</h1>
        <p>
          {owner ? o.customer + ' · ' : ''}Project #{numberFor(o.project_id)} · Updated {date(o.updated_at)}
        </p>
      </header>
      {notice && (
        <div className="q-success" role="status">
          <CheckCircle2 size={18} />
          {notice}
        </div>
      )}
      <div className="q-layout">
        <div className="q-stack">
          <div className="q-panel q-stack q-pad">
            <div className="q-between">
              <span className="eyebrow">Simulation only</span>
              <Badge order={o} />
            </div>
            <div>
              <strong className="order-total">{total(o)}</strong>
              <small>
                {o.currency === 'MMK' ? 'Bank transfer · Manual review' : 'Historical order'} · No real funds
              </small>
            </div>
            <p>{guidance(o, owner)}</p>
            {reason &&
              ['reject', 'hold', 'cancel', 'request_refund'].includes(o.history[0]?.action ?? '') && (
                <p className="q-notice">{reason}</p>
              )}
            {o.bank_account && <BankDetails account={o.bank_account} copyable={!owner} />}
            {owner && !o.bank_configured && o.currency === 'MMK' && (
              <AccountSettings csrf={session.csrf_token} user={session.user.id} />
            )}
            <dl className="order-summary">
              {o.status === 'awaiting_payment' && (
                <div>
                  <dt>Checkout deadline</dt>
                  <dd>{date(o.due_at)}</dd>
                </div>
              )}
              {!design && (
                <div>
                  <dt>Mock stock & capacity</dt>
                  <dd>
                    {o.hold === 'held' && o.hold_until
                      ? 'Until ' + date(o.hold_until)
                      : o.hold === 'firm'
                        ? 'Reserved'
                        : o.hold === 'expired'
                          ? 'Expired'
                          : 'No reservation'}
                  </dd>
                </div>
              )}
              {o.settlement_reference && (
                <div>
                  <dt>Settlement ID</dt>
                  <dd>{o.settlement_reference}</dd>
                </div>
              )}
              {o.credited_at && (
                <div>
                  <dt>Credit recorded</dt>
                  <dd>{date(o.credited_at)}</dd>
                </div>
              )}
              {o.refunded_at && (
                <div>
                  <dt>Refund recorded</dt>
                  <dd>{date(o.refunded_at)}</dd>
                </div>
              )}
            </dl>
            {owner && o.has_receipt && (
              <Button
                variant="secondary"
                onClick={() =>
                  void apiDownload(`/owner/orders/${id}/receipt`, 'transfer-proof.jpg').catch(() =>
                    fail('Could not retrieve the receipt. Please retry.'),
                  )
                }
              >
                <Download size={16} /> Download screenshot
              </Button>
            )}
            {downloadError && <p role="alert">{downloadError}</p>}
            {o.actions.length > 0 && (
              <div className="q-actions">
                {o.actions.map((action, i) => (
                  <Button
                    key={action}
                    variant={i ? 'secondary' : 'primary'}
                    className={['cancel', 'reject', 'request_refund'].includes(action) ? 'q-critical' : ''}
                    onClick={() => {
                      notify('')
                      setSheet({ order: o, action })
                    }}
                  >
                    {actionName(action, o)}
                  </Button>
                ))}
              </div>
            )}
            {design && o.status === 'confirmed' && (
              <Link className="q-link" to={home(owner) + '/design-requests/' + id}>
                Open design workspace <ArrowRight size={16} />
              </Link>
            )}
          </div>
          <section className="q-panel q-pad q-stack">
            <div className="q-between">
              <h2>Order summary</h2>
              <Link className="q-link" to={home(owner) + '/quotations/' + id}>
                Quotation v{o.quote_version}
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
          </section>
        </div>
        <aside className="q-panel q-pad">
          <div className="q-between">
            <h2>Stage activity</h2>
            <ShieldCheck size={20} />
          </div>
          <ol className="q-history">
            {o.history.map((event) => (
              <li key={event.version}>
                <b>{history[event.action] ?? event.action}</b>
                <small>{date(event.created_at)}</small>
                {event.reason && <p>{event.reason}</p>}
              </li>
            ))}
          </ol>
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
  const { session } = useAuth()
  const { orderId } = useParams()
  if (!session)
    return (
      <ErrorState title="Orders are private" description="Open 3DPS in Telegram to review your orders." />
    )
  return orderId ? (
    <Detail key={orderId} id={orderId} session={session} owner={owner} />
  ) : (
    <List session={session} owner={owner} />
  )
}
