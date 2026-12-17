import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import {
  ArrowLeft,
  ArrowRight,
  Box,
  ChevronRight,
  CheckCircle2,
  History,
  PackageCheck,
  PenTool,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { ErrorState, LoadingState, EmptyState } from '../../components/ui/States'
import { apiRequest } from '../../lib/api/client'
import { format, period } from '../../lib/datetime'
import { useAuth } from '../auth/context'
import { Review } from './Review'
import {
  phases,
  label,
  next,
  labels,
  historyLabels,
  type Schema,
  type Selection,
  type Action,
  type Work,
  type Job,
} from './work'
import '../scheduling/schedule.css'
import './production.css'

function Board({ user }: { user: string }) {
  const [closed, setClosed] = useState(false)
  const [offset, setOffset] = useState(0)
  const query = useQuery({
    queryKey: ['work', user, closed, offset],
    queryFn: ({ signal }) =>
      apiRequest<Schema['WorkPage']>(`/owner/production?closed=${closed}&offset=${offset}`, { signal }),
    refetchInterval: 30000,
  })
  return (
    <>
      <div className="sc-flex">
        <Link className="sc-link" to="/owner">
          <ArrowLeft size={17} /> Workshop
        </Link>
        <button aria-label="Refresh production" className="icon-button" onClick={() => void query.refetch()}>
          <RefreshCw size={18} />
        </button>
      </div>
      <header className="sc-hero work-hero">
        <div className="eyebrow">Workshop · Simulation</div>
        <h1>Production & delivery</h1>
        <p>Manage print attempts, quality checks and design handoffs.</p>
      </header>
      <div className="sc-tabs work-tabs">
        {[false, true].map((value) => (
          <button
            key={String(value)}
            aria-pressed={closed === value}
            onClick={() => {
              setOffset(0)
              setClosed(value)
            }}
          >
            {value ? 'Completed' : 'Active orders'}
          </button>
        ))}
      </div>
      <section className="sc-panel">
        {query.isError ? (
          <ErrorState title="Production unavailable" onRetry={() => void query.refetch()} />
        ) : !query.data ? (
          <LoadingState />
        ) : !query.data.items.length ? (
          <EmptyState
            title={closed ? 'No completed orders' : 'No active work'}
            description={
              closed
                ? 'Completed deliveries will appear here.'
                : 'Approved print schedules and paid design orders will appear here.'
            }
            icon={PackageCheck}
          />
        ) : (
          query.data.items.map((item) => (
            <Link className="sc-row" key={item.order_id} to={'/owner/work/' + item.order_id}>
              <span className="work-icon">{item.stage === 'printing' ? <Box /> : <PenTool />}</span>
              <div>
                <div className="sc-flex">
                  <strong>{item.customer}</strong>
                  <span
                    className="sc-tag"
                    data-state={item.phase === 'review_required' ? 'on_hold' : closed ? 'confirmed' : ''}
                  >
                    {phases[item.phase]}
                  </span>
                </div>
                <small>
                  {item.title} · #{item.order_id.slice(0, 8)}
                </small>
              </div>
              <ChevronRight size={18} />
            </Link>
          ))
        )}
        {(offset > 0 || query.data?.more) && (
          <div className="sc-flex">
            <Button variant="secondary" disabled={!offset} onClick={() => setOffset(offset - 20)}>
              Previous
            </Button>
            <Button variant="secondary" disabled={!query.data?.more} onClick={() => setOffset(offset + 20)}>
              Next
            </Button>
          </div>
        )}
      </section>
      <Link className="sc-link" to="/owner/production">
        Review print schedule <ArrowRight size={16} />
      </Link>
    </>
  )
}

function AttemptCard({ job: j, choose }: { job: Job; choose: (a: Action) => void }) {
  const active = ['queued', 'running', 'paused'].includes(j.status)
  const qc = j.completed > 0 && j.passed === null
  const actions: Action[] =
    j.status === 'running'
      ? ['finish', 'pause', 'fail']
      : j.status === 'queued'
        ? j.can_start
          ? ['start', 'cancel']
          : ['cancel']
        : j.status === 'paused'
          ? j.can_start
            ? ['resume', 'cancel']
            : ['cancel']
          : qc
            ? ['inspect']
            : j.retry
              ? ['reprint']
              : []
  return (
    <article className="sc-panel">
      <div className="sc-flex">
        <span className="eyebrow">
          Attempt {j.attempt}
          {j.parent ? ' · Reprint of ' + j.parent : ''}
        </span>
        <span
          className="sc-tag"
          data-state={
            qc ? 'held' : j.status === 'failed' ? 'on_hold' : j.passed === j.quantity ? 'confirmed' : ''
          }
        >
          {qc ? 'Inspect output' : j.status}
        </span>
      </div>
      <h2>
        {j.item} × {j.quantity}
      </h2>
      <div className="sc-slot">
        <strong>{j.printer}</strong>
        <small>{period(j.start, j.end)} · Local time</small>
        {active && (
          <small>
            {j.spools.join(', ')} · {j.available} g reserved for this item
          </small>
        )}
      </div>
      {actions.length > 0 && (
        <div className="work-actions">
          {actions.map((action, i) => (
            <Button
              key={action}
              variant={i || action === 'cancel' ? 'secondary' : 'primary'}
              className={['fail', 'cancel'].includes(action) ? 'work-danger' : ''}
              onClick={() => choose(action)}
            >
              {labels[action]}
            </Button>
          ))}
        </div>
      )}
      {(!active || Number(j.grams) + Number(j.waste) > 0) && (
        <div className="work-results">
          <div>
            <span>Finished</span>
            <strong>
              {j.completed} / {j.quantity}
            </strong>
          </div>
          <div>
            <span>Parts</span>
            <strong>{j.grams} g</strong>
          </div>
          <div>
            <span>Waste</span>
            <strong>{j.waste} g</strong>
          </div>
          <div>
            <span>Material cost</span>
            <strong>{j.cost} MMK</strong>
          </div>
        </div>
      )}
      {j.passed !== null && (
        <p>
          <strong>{j.passed} passed</strong> · {j.rework} rework · {j.rejected} rejected
        </p>
      )}
      {j.needs_retry && (
        <div className="sc-warning">
          {j.retry ? (
            <p>
              {j.retry.quantity} {j.retry.quantity === 1 ? 'unit' : 'units'} outstanding. Review the
              replacement schedule and stock before approving.
            </p>
          ) : (
            <p>No suitable time available. Add a compatible shift and refresh.</p>
          )}
        </div>
      )}
      {active && !j.can_start && j.status !== 'running' && (
        <p>The window or profile is unavailable. Cancel the attempt to review a replacement.</p>
      )}
    </article>
  )
}

function Overview({ work: w, choose }: { work: Work; choose: (a: Action) => void }) {
  const p = w.progress
  const action = next(w)
  return (
    <>
      <header className="sc-hero work-hero">
        <div className="eyebrow">Simulation · #{w.order_id.slice(0, 8)}</div>
        <h1>{w.customer}</h1>
        <strong>{phases[p.phase]}</strong>
        {p.total > 0 && (
          <>
            <progress aria-label="Quality passed" max={p.total} value={p.passed} />
            <div className="sc-flex">
              <span>
                {p.passed} of {p.total} passed QC
              </span>
              <span>{p.method === 'pickup' ? 'Pickup' : 'Delivery'}</span>
            </div>
          </>
        )}
      </header>
      {w.design_id ? (
        <section className="sc-panel">
          <h2>
            <PenTool size={18} /> Design handoff
          </h2>
          <p>{w.scope}</p>
          <strong>{w.digital ? 'Digital file included' : 'Manufacturing only · No download'}</strong>
          {p.design_version && (
            <p>
              Approved version {p.design_version} · {w.release_name || p.file_name || 'Manufacturing design'}
            </p>
          )}
          {p.phase !== 'completed' && !w.release_version && (
            <p>
              Link the final model to the proof and obtain customer approval before completing the design.
            </p>
          )}
          <Link className="sc-link" to={'/owner/design-requests/' + w.order_id}>
            Review design <ChevronRight size={16} />
          </Link>
          {action && <Button onClick={() => choose(action)}>{label(action, w)}</Button>}
        </section>
      ) : (
        <section className="sc-panel">
          <h2>
            <PackageCheck size={19} /> {p.method === 'pickup' ? 'Pickup' : 'Delivery'}
          </h2>
          {w.notes && <p>{w.notes}</p>}
          {p.details && (
            <div className="sc-slot">
              <small>Shared with customer</small>
              <strong>{p.details}</strong>
            </div>
          )}
          {action ? (
            <Button onClick={() => choose(action)}>{label(action, w)}</Button>
          ) : p.phase === 'completed' ? (
            <p>Handover recorded and order closed.</p>
          ) : p.phase === 'review_required' ? (
            <>
              <p>
                Review the missing units and approve a reprint, or open the order to arrange a full refund.
              </p>
              <Link className="sc-link" to={'/owner/orders/' + w.order_id}>
                Review refund options <ChevronRight size={16} />
              </Link>
            </>
          ) : (
            <p>All ordered units must pass inspection before packing.</p>
          )}
        </section>
      )}
    </>
  )
}

function Detail({ id, user }: { id: string; user: string }) {
  const [offset, setOffset] = useState(0)
  const [selection, setSelection] = useState<Selection | null>(null)
  const [notice, setNotice] = useState('')
  const query = useQuery({
    queryKey: ['work', user, id, offset],
    queryFn: ({ signal }) => apiRequest<Work>(`/owner/production/${id}?offset=${offset}`, { signal }),
    refetchInterval: 30000,
  })
  const w = query.data
  if (query.isError)
    return (
      <ErrorState
        title="Work unavailable"
        description="Check payment and the approved assignment in Orders."
        onRetry={() => void query.refetch()}
      />
    )
  if (!w) return <LoadingState />
  function choose(work: Work, action: Action, job?: Job) {
    setNotice('')
    setSelection(job ? { work, action, job } : { work, action })
  }
  return (
    <>
      <div className="sc-flex">
        <Link className="sc-link" to="/owner/work">
          <ArrowLeft size={16} /> Production
        </Link>
        <Link className="sc-link" to={'/owner/orders/' + id}>
          View order <ChevronRight size={16} />
        </Link>
      </div>
      {notice && (
        <div role="status" className="sc-callout">
          <CheckCircle2 size={18} />
          {notice}
        </div>
      )}
      <div className="sc-columns">
        <div className="work-stack">
          <Overview work={w} choose={(a) => choose(w, a)} />
        </div>
        <div className="work-stack">
          {!!w.jobs.length && (
            <>
              <h2>
                <ShieldCheck size={20} /> Attempts & quality
              </h2>
              {[...w.jobs].reverse().map((j) => (
                <AttemptCard key={j.assignment_id} job={j} choose={(a) => choose(w, a, j)} />
              ))}
            </>
          )}
          <section className="sc-panel">
            <h2>
              <History size={19} /> Decision history
            </h2>
            {!w.events.length && <p>Private notes and decisions will appear here.</p>}
            {w.events.map((e) => (
              <article className="sc-log" key={e.created_at}>
                <div className="sc-flex">
                  <strong>{historyLabels[e.action as Action] || e.action}</strong>
                  <small>{format(e.created_at)}</small>
                </div>
                <p>{e.reason}</p>
                {e.job_id &&
                  w.jobs
                    .filter((j) => j.job_id === e.job_id)
                    .map((j) => (
                      <small key={j.assignment_id}>
                        {j.item} · Attempt {j.attempt}
                      </small>
                    ))}
                {e.downtime_minutes != null && <small>Downtime · {e.downtime_minutes} min</small>}
              </article>
            ))}
            {(w.more || offset > 0) && (
              <div className="sc-flex">
                <Button disabled={!offset} variant="secondary" onClick={() => setOffset(offset - 20)}>
                  Newer
                </Button>
                <Button disabled={!w.more} variant="secondary" onClick={() => setOffset(offset + 20)}>
                  Older
                </Button>
              </div>
            )}
          </section>
        </div>
      </div>
      {selection && (
        <Review
          selection={selection}
          close={() => setSelection(null)}
          done={(msg) => {
            setSelection(null)
            setNotice(msg)
            setOffset(0)
          }}
        />
      )}
    </>
  )
}

export default function Production() {
  const { session } = useAuth()
  const { orderId } = useParams()
  if (session?.user.role !== 'owner') return <ErrorState title="Owner sign-in required" />
  return (
    <section className="schedule work">
      {orderId ? (
        <Detail key={orderId} id={orderId} user={session.user.id} />
      ) : (
        <Board user={session.user.id} />
      )}
    </section>
  )
}
