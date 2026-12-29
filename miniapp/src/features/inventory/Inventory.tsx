import { useListLimit } from '../../components/layout/useListLimit'
import { useCopy } from '../../i18n/language'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import {
  AlertTriangle,
  ArrowLeft,
  Boxes,
  ChevronRight,
  ClipboardCheck,
  History,
  Plus,
  RefreshCw,
  Search,
  SlidersHorizontal,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams, useNavigate, useSearchParams } from 'react-router-dom'
import { Button } from '../../components/ui/Button'
import { EmptyState, ErrorState, LoadingState } from '../../components/ui/States'
import { apiRequest } from '../../lib/api/client'
import { useAuth } from '../auth/context'
import { date, price } from '../quotations/shared'
import {
  base,
  color,
  events,
  free,
  isLow,
  weight,
  type Row,
  type Schema,
  type Spool,
  type Edit,
} from './stock'
import StockDialog from './StockDialog'
import './inventory.css'

const detailSize = 12
type Props = { user: string; open: (edit: Edit) => void }
function Totals({ row }: { row: Pick<Row, 'on_hand' | 'reserved'> }) {
  const copy = useCopy()

  const ratio = Number(row.on_hand) ? Number(row.reserved) / Number(row.on_hand) : 0
  return (
    <div className="stock-totals">
      <div>
        <span>{copy('Available')}</span>
        <strong>{weight(free(row))}</strong>
      </div>
      <div>
        <span>{copy('Reserved')}</span>
        <strong>{weight(row.reserved)}</strong>
      </div>
      <div>
        <span>{copy('On hand')}</span>
        <strong>{weight(row.on_hand)}</strong>
      </div>
      <div className="stock-track" aria-hidden="true">
        <i style={{ width: (Number(row.on_hand) ? 100 * (1 - ratio) : 0) + '%' }} />
        <i style={{ width: 100 * ratio + '%' }} />
      </div>
    </div>
  )
}
function Pager({
  offset,
  more,
  set,
  size = detailSize,
}: {
  size?: number
  offset: number
  more: boolean
  set: (n: number) => void
}) {
  const copy = useCopy()

  if (!offset && !more) return null
  return (
    <div className="stock-flex stock-pager">
      <Button variant="secondary" disabled={!offset} onClick={() => set(Math.max(0, offset - size))}>
        {copy('Previous')}
      </Button>
      <span>
        {copy('Page')} {Math.floor(offset / size) + 1}
      </span>
      <Button variant="secondary" disabled={!more} onClick={() => set(offset + size)}>
        {copy('Next')}
      </Button>
    </div>
  )
}
function Roll({ row }: { row: Row }) {
  return (
    <span className="stock-roll" aria-hidden="true">
      <i data-color={color(row)} />
    </span>
  )
}
function Refresh({ reload, busy }: { reload: () => void; busy: boolean }) {
  const copy = useCopy()

  return (
    <button className="icon-button" aria-label={copy('Refresh stock')} onClick={reload} disabled={busy}>
      <RefreshCw />
    </button>
  )
}

function Overview({ user, open }: Props) {
  const copy = useCopy()

  const [initial] = useSearchParams()
  const [low, setLow] = useState(initial.get('low') === 'true')
  const [input, setInput] = useState(initial.get('search')?.slice(0, 80) ?? '')
  const [search, setSearch] = useState(input)
  const limit = useListLimit('stock')
  const [offset, setOffset] = useState(() =>
    Math.min(10000, Math.max(0, parseInt(initial.get('offset') ?? '0', 10) || 0)),
  )
  // Keep typing local. Route changes reset Telegram keyboard focus and scroll position.
  useEffect(() => {
    if (input === search) return
    const timer = setTimeout(() => {
      setSearch(input)
      setOffset(0)
    }, 200)
    return () => clearTimeout(timer)
  }, [input, search])
  const params = new URLSearchParams({ search, low: String(low), offset: String(offset) })
  const query = useQuery({
    queryKey: ['stock', user, search, low, offset, limit],
    queryFn: ({ signal }) =>
      apiRequest<Schema['StockPage']>(`${base}?limit=${limit}&${params.toString()}`, { signal }),
    placeholderData: keepPreviousData,
    staleTime: 0,
    refetchInterval: 30000,
  })
  const data = query.data
  return (
    <>
      <header className="stock-flex stock-title">
        <div>
          <div className="eyebrow">{copy('Workshop · Simulation')}</div>
          <h1>{copy('Filament inventory')}</h1>
        </div>
        <Button onClick={() => open({ action: 'spools' })}>
          <Plus size={18} />
          {copy('Receive spool')}
        </Button>
      </header>
      {data && <Totals row={data} />}
      <section className="stock-box">
        <div className="stock-flex">
          <h2>
            {copy('Spools')} {data && <small>({data.spool_count})</small>}
          </h2>
          <Refresh busy={query.isFetching} reload={() => void query.refetch()} />
        </div>
        <div className="stock-tools">
          <label>
            <Search size={18} />
            <input
              type="search"
              aria-label={copy('Find spools')}
              placeholder={copy('Search')}
              title={copy('Search label, material, brand or shelf')}
              maxLength={80}
              value={input}
              onChange={(e) => setInput(e.target.value)}
            />
          </label>
          <button
            aria-pressed={low}
            onClick={() => {
              setLow(!low)
              setOffset(0)
            }}
          >
            <AlertTriangle size={16} />
            {copy('Low stock')} {data && <b>{data.low_variants}</b>}
          </button>
        </div>
        {low && <p>{copy('Showing spools from variants at or below their minimum available weight.')}</p>}
        {query.isError ? (
          <ErrorState title={copy('Couldn’t load stock')} onRetry={() => void query.refetch()} />
        ) : !data ? (
          <LoadingState label={copy('Checking stock…')} />
        ) : !data.rows.length ? (
          <>
            <EmptyState
              icon={Boxes}
              title={data.spool_count ? copy('No matching spools') : copy('Receive your first spool')}
              description={
                data.spool_count
                  ? copy('Clear filters to see all filament.')
                  : copy(
                      'Enter the net weight of existing filament as opening stock, or record a new purchase.',
                    )
              }
            />
            {!!data.spool_count && (
              <Button
                variant="secondary"
                onClick={() => {
                  setInput('')
                  setSearch('')
                  setLow(false)
                  setOffset(0)
                }}
              >
                {copy('Clear filters')}
              </Button>
            )}
          </>
        ) : (
          <div className="stock-list" aria-busy={query.isFetching}>
            {data.rows.map((r) => (
              <Link key={r.id} to={base + '/' + r.id + '?' + params.toString()} className="stock-row">
                <Roll row={r} />
                <div>
                  <strong>
                    {r.material} · {color(r)}
                  </strong>{' '}
                  {isLow(r) && <span className="stock-alert">{copy('Low')}</span>}
                  <small>
                    {r.brand} · {r.diameter_mm} mm
                  </small>
                  <small>
                    {r.label} · {r.location}
                  </small>
                </div>
                <div className="stock-amount">
                  <strong>{weight(free(r))}</strong>
                  <small>{copy('available')}</small>
                  <small>
                    {weight(r.reserved)} {copy('reserved')}
                  </small>
                </div>
                <ChevronRight size={17} />
              </Link>
            ))}
          </div>
        )}
        {data && <Pager size={limit} offset={offset} more={data.total > offset + limit} set={setOffset} />}
      </section>
    </>
  )
}

function Detail({ id, user, open }: Props & { id: string }) {
  const copy = useCopy()

  const [offset, setOffset] = useState(0)
  const [active, setActive] = useState(0)
  const [params] = useSearchParams()
  const query = useQuery({
    queryKey: ['stock', user, id, offset, active],
    queryFn: ({ signal }) =>
      apiRequest<Spool>(
        `${base}/spools/${encodeURIComponent(id)}?limit=${detailSize}&offset=${offset}&allocation_offset=${active}`,
        { signal },
      ),
    staleTime: 0,
    refetchInterval: 30000,
  })
  const r = query.data
  return (
    <>
      <div className="stock-flex">
        <Link className="stock-link" to={base + '?' + params.toString()}>
          <ArrowLeft size={17} />
          {copy('Inventory')}
        </Link>
        <Refresh busy={query.isFetching} reload={() => void query.refetch()} />
      </div>
      {query.isError ? (
        <ErrorState title={copy('Couldn’t open this spool')} onRetry={() => void query.refetch()} />
      ) : !r ? (
        <LoadingState label={copy('Opening spool…')} />
      ) : (
        <>
          <header className="stock-flex stock-title">
            <div className="stock-identity">
              <Roll row={r} />
              <div>
                <div className="eyebrow">
                  {copy('Simulation ·')} {r.label}
                </div>
                <h1>
                  {r.material} · {color(r)}
                </h1>
                <p>
                  {r.brand} · {r.diameter_mm} mm · {r.location}
                </p>
              </div>
            </div>
            <Button onClick={() => open({ action: 'adjustments', spool: r })}>
              <ClipboardCheck size={18} />
              {copy('Adjust stock')}
            </Button>
          </header>
          <Totals row={r} />
          <div className="stock-columns">
            <div className="stock-stack">
              <section className="stock-box">
                <h2>
                  {copy('Reservations')} <small>· {weight(r.reserved)}</small>
                </h2>
                {!r.reservations.length && !active && <p>{copy('No active reservations for this spool.')}</p>}
                {r.reservations.map((a) => (
                  <div className="stock-entry" key={a.id}>
                    <div className="stock-flex">
                      <Link className="stock-link" to={'/owner/orders/' + a.order_id}>
                        {copy('Order #')}
                        {a.order_id.slice(0, 8)}
                      </Link>
                      <strong>
                        {weight(a.remaining_grams)} {copy('left')}
                      </strong>
                    </div>
                    <small>
                      {copy('Item')} {a.order_item_id.slice(0, 8)} ·{' '}
                      {a.status === 'held'
                        ? copy('Held until ') + date(a.expires_at)
                        : a.order_status === 'queued'
                          ? copy('Queued')
                          : a.order_status === 'in_production'
                            ? copy('In production')
                            : a.order_status === 'confirmed'
                              ? copy('Awaiting assignment')
                              : copy('On hold')}
                    </small>
                    {a.status === 'firm' && a.order_status === 'in_production' && (
                      <Link className="stock-link" to={'/owner/work/' + a.order_id}>
                        {copy('Open production')}
                      </Link>
                    )}
                    {a.status === 'firm' && a.order_status === 'confirmed' && (
                      <Link className="stock-link" to={'/owner/jobs/' + a.order_id}>
                        {copy('Review assignment')}
                      </Link>
                    )}
                    {a.status === 'firm' && a.order_status === 'queued' && (
                      <Button
                        variant="secondary"
                        onClick={() => open({ action: 'usage', spool: r, allocation: a })}
                      >
                        {copy('Record usage')}
                      </Button>
                    )}
                  </div>
                ))}
                <Pager offset={active} more={r.more_reservations} set={setActive} />
              </section>
              <section className="stock-box">
                <div className="stock-flex">
                  <h2>{copy('Reorder point')}</h2>
                  {isLow(r) && <span className="stock-alert">{copy('Low stock')}</span>}
                </div>
                <p>
                  {weight(r.variant_free)} {copy('available across matching spools. Alert at')}{' '}
                  {weight(r.minimum_g)} {copy('or less.')}
                </p>
                <Button variant="secondary" onClick={() => open({ action: 'minimum', spool: r })}>
                  <SlidersHorizontal size={16} />
                  {copy('Edit minimum')}
                </Button>
              </section>
              <details className="stock-box">
                <summary>{copy('Receipt details')}</summary>
                <dl>
                  {[
                    ['Received', date(r.purchased_at)],
                    ['Initial net', weight(r.purchased_grams)],
                    ['Tare', r.tare_grams ? weight(r.tare_grams) : 'Unknown'],
                    ['Cost', price(r.cost_total, 'MMK')],
                    ['Supplier', r.supplier || 'Unspecified'],
                    ['Contact', r.contact || '—'],
                  ].map(([k, v]) => (
                    <div className="stock-flex" key={k}>
                      <dt>{copy(k ?? '')}</dt>
                      <dd>{v}</dd>
                    </div>
                  ))}
                </dl>
              </details>
            </div>
            <section className="stock-box">
              <h2>
                <History size={18} /> {copy('Stock history')}
              </h2>
              {r.events.map((e) => (
                <div className="stock-entry" key={e.id}>
                  <div className="stock-flex">
                    <strong>{copy(events[e.kind] ?? e.kind)}</strong>
                    {Number(e.delta) !== 0 ? (
                      <strong className="stock-delta">
                        {Number(e.delta) > 0 ? '+' : ''}
                        {weight(e.delta)}
                      </strong>
                    ) : (
                      e.grams && <span>{weight(e.grams)}</span>
                    )}
                  </div>
                  <p>{e.reason}</p>
                  {Number(e.waste) > 0 && (
                    <small>
                      {copy('Includes')} {weight(e.waste)} {copy('waste')}
                    </small>
                  )}
                  <small>
                    {date(e.created_at)}{' '}
                    {e.order_id && (
                      <>
                        · <Link to={'/owner/orders/' + e.order_id}>#{e.order_id.slice(0, 8)}</Link>{' '}
                        {copy('· Item')} {e.order_item_id?.slice(0, 8)}
                      </>
                    )}
                  </small>
                </div>
              ))}
              <Pager offset={offset} more={r.more_events} set={setOffset} />
            </section>
          </div>
        </>
      )}
    </>
  )
}

export default function Inventory() {
  const copy = useCopy()

  const { session } = useAuth()
  const { spoolId } = useParams()
  const navigate = useNavigate()
  const [edit, setEdit] = useState<Edit | null>(null)
  const [notice, setNotice] = useState('')
  if (!session)
    return (
      <ErrorState
        title={copy('Owner sign-in required')}
        description={copy('Open the workshop in Telegram to manage inventory.')}
      />
    )
  const props = {
    user: session.user.id,
    open: (value: Edit) => {
      setNotice('')
      setEdit(value)
    },
  }
  return (
    <section className={spoolId ? 'stock stock-stack' : 'stock stock-stack tab-list'}>
      {notice && (
        <div className="stock-notice stock-flex" role="status">
          {copy(notice)}
          <button onClick={() => setNotice('')}>{copy('Dismiss')}</button>
        </div>
      )}
      {spoolId ? <Detail {...props} id={spoolId} key={spoolId} /> : <Overview {...props} />}
      {edit && (
        <StockDialog
          edit={edit}
          csrf={session.csrf_token}
          close={() => setEdit(null)}
          saved={(id) => {
            setEdit(null)
            setNotice(
              {
                spools: 'Spool received',
                adjustments: 'Stock updated',
                usage: 'Usage recorded',
                minimum: 'Minimum updated',
              }[edit.action],
            )
            if (edit.action === 'spools') void navigate(base + '/' + id)
          }}
        />
      )}
    </section>
  )
}
