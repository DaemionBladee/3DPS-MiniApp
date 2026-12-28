import { useCopy } from '../../i18n/language'
import { useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowLeft,
  CalendarDays,
  CheckCircle2,
  ChevronRight,
  Clock3,
  Layers3,
  Plus,
  Printer,
  RefreshCw,
  Wrench,
  X,
} from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { EmptyState, ErrorState, LoadingState } from '../../components/ui/States'
import { useAuth } from '../auth/context'
import { apiRequest } from '../../lib/api/client'
import { ShiftDialog, type ShiftEdit } from './Dialogs'
import { Job } from './Job'
import { duration, format, period, material, type Fleet, type Schema } from './shared'
import './schedule.css'

const tabs = [
  ['/owner/production', 'Queue'],
  ['/owner/production?view=calendar', 'Calendar'],
  ['/owner/printers', 'Printers'],
] as const
const size = 16
const states = { queued: 'Queued', on_hold: 'On hold', awaiting_assignment: 'Needs approval' }
function Work({ user, calendar }: { user: string; calendar: boolean }) {
  const copy = useCopy()

  const [offset, setOffset] = useState(0)
  const query = useQuery<Schema['HoldPage' | 'QueuePage']>({
    queryKey: ['schedule', user, calendar, offset],
    queryFn: ({ signal }) =>
      calendar
        ? apiRequest<Schema['HoldPage']>(`/owner/capacity-holds?limit=${size}&offset=${offset}`, { signal })
        : apiRequest<Schema['QueuePage']>(`/owner/jobs?limit=${size}&offset=${offset}`, { signal }),
    refetchInterval: 30000,
    staleTime: 0,
  })
  const data = query.data
  if (query.isError) return <ErrorState onRetry={() => void query.refetch()} />
  if (!data) return <LoadingState label={copy('Checking reservations…')} />
  return (
    <section className="sc-panel">
      <div className="sc-flex">
        <h2>{calendar ? copy('Reserved windows') : copy('Paid print orders')}</h2>
        <small>{copy('Local time')}</small>
      </div>
      {!data.items.length ? (
        <EmptyState
          icon={calendar ? CalendarDays : Layers3}
          title={calendar ? copy('No time reserved') : copy('No paid print orders')}
          description={
            calendar
              ? copy('Active checkout and confirmed windows appear here.')
              : copy('Once you verify a printing payment, review its proposed schedule here.')
          }
        />
      ) : (
        data.items.map((item) =>
          'state' in item ? (
            <Link key={item.order_id} className="sc-row" to={'/owner/jobs/' + item.order_id}>
              <div>
                <div className="sc-flex">
                  <strong>{item.title}</strong>
                  <span className="sc-tag" data-state={item.state}>
                    {copy(states[item.state])}
                  </span>
                </div>
                <small>
                  #{item.order_id.slice(0, 8)} · {item.customer}
                  {!!item.quantity && ' · Qty ' + item.quantity}
                </small>
                <p>
                  <Clock3 size={15} />
                  {item.start && item.end ? period(item.start, item.end) : copy('Review resources')}
                </p>
              </div>
              <ChevronRight size={18} />
            </Link>
          ) : (
            <Link
              key={item.printer_id + item.start}
              className="sc-row"
              to={
                item.in_production
                  ? '/owner/work/' + item.order_id
                  : item.status === 'confirmed'
                    ? '/owner/jobs/' + item.order_id
                    : '/owner/orders/' + item.order_id
              }
            >
              <div className="sc-slot">
                <div className="sc-flex">
                  <b>{period(item.start, item.end)}</b>
                  <span className="sc-tag" data-state={item.status}>
                    {item.status === 'held'
                      ? copy('Checkout')
                      : item.in_production
                        ? copy('In production')
                        : copy('Confirmed')}
                  </span>
                </div>
                <strong>
                  {item.printer} {copy('· Qty')} {item.quantity}
                </strong>
                <small>
                  #{item.order_id.slice(0, 8)} ·{' '}
                  {item.profile.replace('virtual-dev-', '').replace('-dev-', ' · ').toUpperCase()}
                </small>
                {item.expires_at && (
                  <small>
                    {copy('Hold expires')} {format(item.expires_at)}
                  </small>
                )}
              </div>
              <ChevronRight size={17} />
            </Link>
          ),
        )
      )}
      {(offset > 0 || data.more) && (
        <div className="sc-flex">
          <Button variant="secondary" disabled={!offset} onClick={() => setOffset(offset - size)}>
            {copy('Previous')}
          </Button>
          <span>{offset / size + 1}</span>
          <Button variant="secondary" disabled={!data.more} onClick={() => setOffset(offset + size)}>
            {copy('Next')}
          </Button>
        </div>
      )}
    </section>
  )
}
function Machines({ data, open }: { data: Fleet; open: (edit: ShiftEdit) => void }) {
  const copy = useCopy()

  return (
    <>
      <div className="sc-flex">
        <h2>{copy('Virtual printers')}</h2>
        <Button disabled={!data.models.length} onClick={() => open({})}>
          <Plus size={17} />
          {copy('Add printer')}
        </Button>
      </div>
      {!data.models.length && (
        <p role="alert">
          {copy('No active simulation profiles. Register an approved slicing profile to enable shifts.')}
        </p>
      )}
      {!data.printers.length && (
        <section className="sc-panel">
          <EmptyState
            title={copy('Set up your first shift')}
            icon={Printer}
            description={copy(
              'Choose a model, compatible filament and available hours. Only virtual printers contribute time to this simulation.',
            )}
          />
        </section>
      )}
      <div className="sc-machines">
        {data.printers.map((p) => {
          const m = data.models.find((m) => m.id === p.model_id)
          const ready = p.status === 'ready'
          const elapsed = Date.parse(p.end) <= Date.parse(data.server_time)
          const upcoming = Date.parse(p.start) > Date.parse(data.server_time)
          const seconds = (Date.parse(p.end) - Date.parse(p.start)) / 1000
          return (
            <section className="sc-panel" key={p.id}>
              <div className="sc-flex">
                <h2>
                  <Printer size={19} />
                  {p.name}
                </h2>
                <span className="sc-tag" data-state={ready && !elapsed && m ? 'queued' : 'on_hold'}>
                  {!ready
                    ? copy('Maintenance')
                    : !m
                      ? copy('Profile inactive')
                      : elapsed
                        ? copy('Shift ended')
                        : p.reserved_seconds >= seconds
                          ? copy('Fully booked')
                          : upcoming
                            ? copy('Upcoming')
                            : copy('Available')}
                </span>
              </div>
              <p>
                {material(p.material)} ·{' '}
                {m
                  ? m.build.join(' × ') + ' mm · ' + m.nozzle + copy(' mm nozzle')
                  : copy('Check model profile')}
              </p>
              <div className="sc-meter">
                <strong>{period(p.start, p.end)}</strong>
                <div>
                  <i style={{ width: Math.min(100, (100 * p.reserved_seconds) / seconds) + '%' }} />
                </div>
                <small>
                  {duration(p.reserved_seconds)} {copy('reserved of')} {duration(seconds)} ·{' '}
                  {p.affected_orders} {copy(p.affected_orders === 1 ? 'order' : 'orders')}
                </small>
              </div>
              <div className="sc-flex">
                {!p.affected_orders && (
                  <Button variant="secondary" onClick={() => open({ printer: p })}>
                    {ready ? copy('Edit shift') : copy('Restore shift')}
                  </Button>
                )}
                {ready && (
                  <Button variant="ghost" onClick={() => open({ printer: p, maintenance: true })}>
                    <Wrench size={16} />
                    {copy('Maintenance')}
                  </Button>
                )}
              </div>
            </section>
          )
        })}
      </div>
      <section className="sc-panel">
        <h2>{copy('Physical printers')}</h2>
        {data.physical.map((p) => (
          <div className="sc-flex" key={p.name}>
            <strong>{p.name}</strong>
            <span>
              {p.status} · {p.calibrated ? copy('Calibrated') : copy('Uncalibrated')}
            </span>
          </div>
        ))}
        <p>
          {!data.physical.length && 'No physical printers registered. '}
          {copy('Physical devices cannot receive simulation orders.')}
        </p>
      </section>
    </>
  )
}
function Board({ user }: { user: string }) {
  const copy = useCopy()

  const location = useLocation()
  const page =
    location.pathname === '/owner/printers'
      ? 2
      : new URLSearchParams(location.search).get('view') === 'calendar'
        ? 1
        : 0
  const cache = useQueryClient()
  const [edit, setEdit] = useState<ShiftEdit | null>(null)
  const [notice, setNotice] = useState('')
  const fleet = useQuery({
    queryKey: ['schedule', user, 'fleet'],
    queryFn: ({ signal }) => apiRequest<Fleet>('/owner/printers', { signal }),
    refetchInterval: 30000,
    staleTime: 0,
  })
  const data = fleet.data
  const ready =
    data?.printers.filter(
      (p) =>
        p.status === 'ready' &&
        Date.parse(p.end) > Date.parse(data.server_time) &&
        data.models.some((m) => m.id === p.model_id),
    ) ?? []
  return (
    <>
      <div className="sc-flex">
        <Link className="sc-link" to="/owner">
          <ArrowLeft size={16} />
          {copy('Workshop')}
        </Link>
        <button
          className="icon-button"
          disabled={fleet.isFetching}
          aria-label={copy('Refresh schedule')}
          onClick={() => void cache.invalidateQueries({ queryKey: ['schedule'] })}
        >
          <RefreshCw />
        </button>
      </div>
      <header className="sc-hero">
        <div className="sc-flex">
          <div>
            <div className="eyebrow">{copy('Workshop · Simulation')}</div>
            <h1>{copy('Print schedule')}</h1>
          </div>
          <CalendarDays size={34} />
        </div>
        {data && (
          <div className="sc-stats">
            <div>
              <small>{copy('Open shifts')}</small>
              <strong>
                {ready.length} / {data.printers.length}
              </strong>
            </div>
            <div>
              <small>{copy('Reserved time')}</small>
              <strong>{duration(data.printers.reduce((n, p) => n + p.reserved_seconds, 0))}</strong>
            </div>
            <div>
              <small>{copy('Maintenance')}</small>
              <strong>{data.printers.filter((p) => p.status === 'maintenance').length}</strong>
            </div>
          </div>
        )}
      </header>
      <nav className="sc-tabs" aria-label={copy('Schedule views')}>
        {tabs.map(([url, label], i) => (
          <Link
            key={url}
            to={url}
            aria-current={page === i ? 'page' : undefined}
            onClick={() => setNotice('')}
          >
            {copy(label)}
          </Link>
        ))}
      </nav>
      {notice && (
        <div className="sc-callout sc-flex" role="status">
          <span>{copy(notice)}</span>
          <button aria-label={copy('Dismiss')} onClick={() => setNotice('')}>
            <X size={18} />
          </button>
        </div>
      )}
      {fleet.isError ? (
        <ErrorState title={copy('Cannot load printers')} onRetry={() => void fleet.refetch()} />
      ) : !data ? (
        <LoadingState />
      ) : page === 2 ? (
        <Machines data={data} open={setEdit} />
      ) : (
        <>
          {!ready.length && (
            <Link className="sc-callout" to="/owner/printers">
              <CalendarDays size={18} />
              <div>
                <strong>{copy('Add a virtual shift')}</strong>
                <p>{copy('Checkout needs available printer time.')}</p>
              </div>
              <ChevronRight size={18} />
            </Link>
          )}
          <Work key={page} calendar={page === 1} user={user} />
          {page === 0 && (
            <div className="sc-help">
              <CheckCircle2 size={18} />
              <p>
                {copy(
                  'Verified payments reserve time. Only your approval adds a print to the simulation queue.',
                )}
              </p>
            </div>
          )}
        </>
      )}
      {edit && data && (
        <ShiftDialog
          fleet={data}
          edit={edit}
          close={() => setEdit(null)}
          done={(message) => {
            setEdit(null)
            setNotice(message)
          }}
        />
      )}
    </>
  )
}
export default function Schedule() {
  const copy = useCopy()

  const { session } = useAuth()
  const { orderId } = useParams()
  if (!session || session.user.role !== 'owner') return <ErrorState title={copy('Owner sign-in required')} />
  return (
    <section className="schedule">
      {orderId ? <Job key={orderId} id={orderId} user={session.user.id} /> : <Board user={session.user.id} />}
    </section>
  )
}
